#!/usr/bin/env python3
"""저장된 브리핑에 AI 요약·추출을 나중에 채워 넣는 도구.

API 키 없이 돌린 날(규칙 기반)의 결과를 사람이나 다른 Claude 세션이 보강할 때 쓴다.

  # 1) 보강할 항목(핵심 축, AI 요약 없음)을 초록과 함께 내보내기
  python scripts/annotate.py export --data-dir data --since 2026-09-01 --out todo.jsonl

  # 2) todo.jsonl을 읽고 항목별 결과를 {id: {...summarize.OUTPUT_SCHEMA 형식...}} JSON으로 작성

  # 3) 결과를 적용 (점수·축·근거 판정을 다시 계산하고 index.json 갱신)
  python scripts/annotate.py apply --data-dir data --annotations done.json --label "Claude (세션 내 수동 실행)"

초록 원문은 내보내기 파일에만 담기고 data/에는 저장되지 않는다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import pubmed  # noqa: E402
from collectors.http import TIMEOUT, session  # noqa: E402
from pipeline import storage  # noqa: E402
from pipeline.finalize import finalize  # noqa: E402
from pipeline.keywords import Keywords  # noqa: E402
from pipeline.summarize import OUTPUT_SCHEMA, _clean  # noqa: E402


def _load(name: str) -> dict:
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def _days(data_dir: Path, since: str | None, until: str | None = None):
    for p in sorted(data_dir.glob("????-??-??.json")):
        if (since and p.stem < since) or (until and p.stem > until):
            continue
        yield p, json.loads(p.read_text(encoding="utf-8"))


def fetch_abstracts(items: list[dict]) -> dict[str, str]:
    out: dict[str, str] = {}
    pmids = [i["pmid"] for i in items if i.get("pmid")]
    for rec in pubmed.fetch(pmids) if pmids else []:
        out[rec["id"]] = rec["abstract"]
    s = session()
    for i in items:
        if i.get("nct"):
            r = s.get(f"https://clinicaltrials.gov/api/v2/studies/{i['nct']}", params={"format": "json"}, timeout=TIMEOUT)
            if r.ok:
                p = r.json().get("protocolSection", {})
                outc = p.get("outcomesModule", {})
                out[i["id"]] = "\n".join([
                    p.get("descriptionModule", {}).get("briefSummary", ""),
                    "Design: " + json.dumps(p.get("designModule", {}).get("designInfo", {}), ensure_ascii=False),
                    "Enrollment: " + str(p.get("designModule", {}).get("enrollmentInfo", {}).get("count", "")),
                    "Interventions: " + "; ".join(f"{x.get('name')}: {x.get('description', '')}" for x in p.get("armsInterventionsModule", {}).get("interventions", [])),
                    "Primary outcomes: " + "; ".join(o.get("measure", "") for o in outc.get("primaryOutcomes", [])),
                    "Secondary outcomes: " + "; ".join(o.get("measure", "") for o in outc.get("secondaryOutcomes", [])[:8]),
                ])
            time.sleep(0.2)
    return out


def cmd_export(a) -> None:
    todo = []
    for _, day in _days(Path(a.data_dir), a.since, a.until):
        for it in day["items"]:
            if it.get("basis") == "abstract_only" and not a.all:
                continue
            if it.get("reference_only") and not a.include_reference:
                continue
            todo.append(it)
    abstracts = fetch_abstracts(todo)
    with open(a.out, "w", encoding="utf-8") as f:
        for it in todo:
            f.write(json.dumps({
                "id": it["id"], "type": it["type"], "title": it["title"], "journal": it.get("journal"),
                "published": it.get("published"), "authors": it.get("authors"), "evidence": it.get("evidence"),
                "rule_axes": it.get("axes_matched"), "rule_design": it.get("study_design"),
                "abstract": abstracts.get(it["id"], ""),
            }, ensure_ascii=False) + "\n")
    print(f"{len(todo)}건 → {a.out} (초록 {sum(1 for t in todo if abstracts.get(t['id']))}건)")


def cmd_apply(a) -> None:
    weights, kw = _load("weights.json"), Keywords.from_dict(_load("keywords.json"))
    ann = json.loads(Path(a.annotations).read_text(encoding="utf-8"))
    required = set(OUTPUT_SCHEMA["required"])
    applied, bad = 0, []
    data_dir = Path(a.data_dir)
    for path, day in _days(data_dir, None):
        changed = False
        new_items = []
        for it in day["items"]:
            res = ann.get(it["id"])
            if res is None:
                new_items.append(it)
                continue
            missing = required - set(res)
            if missing:
                bad.append((it["id"], sorted(missing)))
                new_items.append(it)
                continue
            it["ai"] = _clean(dict(res))
            new_items.append(finalize(it, weights, kw))
            applied += 1
            changed = True
        if changed:
            day["items"] = sorted(new_items, key=lambda i: (-i["score"], i.get("title", "")))
            day["ai_enabled"] = True
            day["ai_model"] = a.label
            day.setdefault("stats", {})["ai_summarized"] = sum(1 for i in day["items"] if i.get("basis") == "abstract_only")
            path.write_text(json.dumps(day, ensure_ascii=False, indent=1), encoding="utf-8")
    storage.update_index(data_dir)
    print(f"적용 {applied}건" + (f", 필수 필드 누락 {len(bad)}건: {bad[:5]}" if bad else ""))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--data-dir", default=str(ROOT / "data"))
    e.add_argument("--since")
    e.add_argument("--until")
    e.add_argument("--out", required=True)
    e.add_argument("--all", action="store_true", help="이미 AI 요약이 있는 항목도 포함")
    e.add_argument("--include-reference", action="store_true", help="일반 피부노화(참고용) 항목도 포함")
    p = sub.add_parser("apply")
    p.add_argument("--data-dir", default=str(ROOT / "data"))
    p.add_argument("--annotations", required=True)
    p.add_argument("--label", default="Claude (수동 보강)")
    a = ap.parse_args(argv)
    {"export": cmd_export, "apply": cmd_apply}[a.cmd](a)


if __name__ == "__main__":
    main()
