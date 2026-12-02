#!/usr/bin/env python3
"""GLP-1 × 뷰티 데일리 리서치 레이더 실행 진입점.

  python run.py --date today                # 수집 → 정제 → AI 요약·점수 → data/날짜.json
  python run.py --date today --no-ai        # AI 없이 규칙 기반 점수만
  python run.py --date today --mail         # 실행 후 Top 5 메일 발송
  python run.py --date 2026-11-30 --mail-only   # 저장된 결과로 메일만
  python run.py --date today --fixtures tests/fixtures --data-dir /tmp/radar   # 네트워크 없이 샘플로 시험
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from collectors import COLLECTORS  # noqa: E402
from pipeline import mailer, storage  # noqa: E402
from pipeline.dedupe import dedupe  # noqa: E402
from pipeline.filter import tag_and_filter  # noqa: E402
from pipeline.keywords import Keywords  # noqa: E402
from pipeline.score import prescore, score  # noqa: E402
from pipeline.summarize import Summarizer, rule_based_summary  # noqa: E402

log = logging.getLogger("radar")


def load_json(name: str) -> dict:
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def resolve_date(s: str, tz: str) -> date:
    today = datetime.now(ZoneInfo(tz)).date()
    if s == "today":
        return today
    if s == "yesterday":
        return today - timedelta(days=1)
    return date.fromisoformat(s)


def has_ai_credentials() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    # `ant auth login` 프로필도 SDK가 자동으로 읽는다
    return (Path.home() / ".config" / "anthropic").exists()


def collect(kw: Keywords, sources: list[str], start: date, end: date, fixtures: Path | None) -> tuple[list[dict], dict]:
    items, per_source = [], {}
    for name in sources:
        try:
            if fixtures:
                got = json.loads((fixtures / f"{name}.json").read_text(encoding="utf-8"))
            else:
                got = COLLECTORS[name](kw, start, end)
            per_source[name] = len(got)
            items.extend(got)
        except Exception as e:  # 소스 하나가 실패해도 나머지로 진행
            log.error("%s 수집 실패: %s", name, e)
            per_source[name] = f"error: {type(e).__name__}"
    return items, per_source


def run(args) -> dict:
    settings, weights, kw = load_json("settings.json"), load_json("weights.json"), Keywords.from_dict(load_json("keywords.json"))
    d = resolve_date(args.date, settings["timezone"])
    data_dir = Path(args.data_dir)
    start = d - timedelta(days=settings["lookback_days"])
    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    log.info("대상일 %s (수집 구간 %s ~ %s), 소스 %s", d, start, d, sources)

    # 1. 수집
    raw, per_source = collect(kw, sources, start, d, Path(args.fixtures) if args.fixtures else None)

    # 2. 정제: 축 필터·제외 규칙 → 중복 제거(과거 아카이브 포함)
    filtered, fstats = tag_and_filter(raw, kw)
    seen = storage.seen_keys(data_dir, d, settings["seen_window_days"])
    items, dropped_seen = dedupe(filtered, seen)
    log.info("수집 %d → 축 필터 통과 %d → 중복 제거 후 %d (과거 브리핑과 중복 %d)", len(raw), len(filtered), len(items), dropped_seen)

    # 3. AI 요약·점수화 (규칙 점수 상위 N건만)
    ai_enabled = not args.no_ai and has_ai_credentials()
    if not args.no_ai and not ai_enabled:
        log.warning("Claude API 자격 증명이 없어 규칙 기반 점수만 계산합니다 (ANTHROPIC_API_KEY 설정 필요)")
    ai_count = 0
    if ai_enabled and items:
        items.sort(key=lambda i: -prescore(i, weights))
        targets = items[: settings["ai"]["max_items_per_day"]]
        try:
            ai_count = Summarizer(settings, kw).summarize_many(targets)
        except Exception as e:
            log.error("AI 요약 단계 실패, 규칙 기반으로 진행: %s", e)
        log.info("AI 요약 %d/%d건", ai_count, len(targets))

    # 4. 점수 계산 + 출력 필드 정리
    out_items = []
    for it in items:
        s = score(it, weights)
        ai = it.get("ai")
        summary = ai or rule_based_summary(it, kw)
        it.update(
            {
                "axis": s["axis"],
                "score": s["score"],
                "score_breakdown": s["breakdown"],
                "reference_only": s["reference_only"],
                "ai_gated": s["gated"],
                "models": s["models"],
                "marker_groups": s["marker_groups"],
                "summary_ko": summary["summary_ko"],
                "conditions": summary["conditions"],
                "key_findings": summary["key_findings"],
                "implication": summary["implication"],
                "study_design": summary["study_design"],
                "weight_independent": s["weight_independent"],
                "head_to_head": s["head_to_head"],
                "comparison": summary["comparison"],
                "actives": summary["actives"],
                "next_experiment": summary["next_experiment"],
                "ai_relevance": ai.get("relevance") if ai else None,
                "basis": "abstract_only" if ai else "rule_only",
            }
        )
        it.pop("ai", None)
        out_items.append(storage.public_item(it))
    out_items.sort(key=lambda i: (-i["score"], i.get("title", "")))

    counts = {"paper": 0, "preprint": 0, "trial": 0, "patent": 0, "product": 0}
    for it in out_items:
        counts[it["type"]] = counts.get(it["type"], 0) + 1

    payload = {
        "date": d.isoformat(),
        "generated_at": datetime.now(ZoneInfo(settings["timezone"])).isoformat(timespec="seconds"),
        "window": {"start": start.isoformat(), "end": d.isoformat()},
        "ai_enabled": ai_enabled and ai_count > 0,
        "ai_model": settings["ai"]["model"] if ai_count else None,
        "sample": bool(args.fixtures),
        "counts": counts,
        "stats": {
            "collected": len(raw),
            "per_source": per_source,
            "passed_filter": len(filtered),
            "no_axis": fstats["no_axis"],
            "excluded": fstats["excluded"],
            "duplicate_of_past": dropped_seen,
            "final": len(out_items),
            "ai_summarized": ai_count,
        },
        "briefing_threshold": weights["briefing_threshold"],
        "axes": {k: {"name": a.name, "question": a.question} for k, a in kw.axes.items()},
        "model_labels": kw.raw.get("model_labels", {}),
        "items": out_items,
    }
    site = {
        "branding": settings.get("branding", {}),
        "weights": {k: v for k, v in weights.items() if not k.startswith("_")},
        "sources": sources,
        "lookback_days": settings["lookback_days"],
        "ai_model": settings["ai"]["model"],
    }
    path = storage.save_day(data_dir, d, payload, site)
    log.info("저장: %s (%d건, Top 점수 %s)", path, len(out_items), out_items[0]["score"] if out_items else "-")
    return payload


def send_mail(day: dict, args) -> None:
    weights, settings = load_json("weights.json"), load_json("settings.json")
    url = os.environ.get("DASHBOARD_URL") or settings.get("dashboard_url", "")
    subject, txt, html = mailer.render(day, weights, url)
    if args.mail_preview:
        Path(args.mail_preview).write_text(html, encoding="utf-8")
        log.info("메일 미리보기 저장: %s", args.mail_preview)
        return
    if not os.environ.get("SMTP_HOST") or not os.environ.get("MAIL_TO"):
        log.warning("SMTP_HOST/MAIL_TO가 없어 메일을 보내지 않습니다")
        return
    mailer.send(subject, txt, html)
    log.info("메일 발송: %s", subject)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="GLP-1 × 뷰티 데일리 리서치 레이더")
    p.add_argument("--date", default="today", help="today | yesterday | YYYY-MM-DD (KST 기준)")
    p.add_argument("--sources", default="pubmed,biorxiv,ctgov")
    p.add_argument("--no-ai", action="store_true", help="Claude API를 쓰지 않고 규칙 기반 점수만")
    p.add_argument("--data-dir", default=str(ROOT / "data"))
    p.add_argument("--fixtures", help="네트워크 대신 이 폴더의 <source>.json을 수집 결과로 사용 (시험용)")
    p.add_argument("--mail", action="store_true", help="실행 후 Top 5 메일 발송")
    p.add_argument("--mail-only", action="store_true", help="수집 없이 저장된 결과로 메일만")
    p.add_argument("--mail-preview", help="메일을 보내지 않고 HTML을 이 경로에 저장")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.mail_only:
        settings = load_json("settings.json")
        d = resolve_date(args.date, settings["timezone"])
        day = storage.load_day(Path(args.data_dir), d)
        if not day:
            log.error("%s 결과 파일이 없습니다", d)
            return 1
        send_mail(day, args)
        return 0

    day = run(args)
    if args.mail or args.mail_preview:
        send_mail(day, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
