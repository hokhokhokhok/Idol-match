"""data/YYYY-MM-DD.json 아카이브와 data/index.json 목록 관리."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from .dedupe import keys

# 저작권: 초록 원문(abstract)·매칭용 텍스트는 저장하지 않는다
_DROP = {"abstract", "match_text", "axis_evidence", "pub_types"}


def public_item(item: dict) -> dict:
    return {k: v for k, v in item.items() if k not in _DROP}


def day_path(data_dir: Path, d: date) -> Path:
    return data_dir / f"{d.isoformat()}.json"


def load_day(data_dir: Path, d: date) -> dict | None:
    p = day_path(data_dir, d)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def seen_keys(data_dir: Path, d: date, window_days: int) -> set[str]:
    """d 이전 window_days 동안 아카이브에 나온 항목 키 (재실행 시 같은 날짜 파일은 제외)."""
    out: set[str] = set()
    for i in range(1, window_days + 1):
        day = load_day(data_dir, d - timedelta(days=i))
        if not day:
            continue
        for it in day.get("items", []):
            out.update(keys(it))
    return out


def save_day(data_dir: Path, d: date, payload: dict, site: dict | None = None) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    p = day_path(data_dir, d)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    update_index(data_dir, site)
    return p


def update_index(data_dir: Path, site: dict | None = None) -> None:
    days = []
    for p in sorted(data_dir.glob("????-??-??.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        items = d.get("items", [])
        axes: dict[str, int] = {}
        glp1_axes: dict[str, int] = {}
        for i in items:
            axes[i.get("axis", "")] = axes.get(i.get("axis", ""), 0) + 1
            if i.get("glp1"):
                glp1_axes[i.get("axis", "")] = glp1_axes.get(i.get("axis", ""), 0) + 1
        th = d.get("briefing_threshold", 60)
        days.append({
            "date": d.get("date", p.stem),
            "counts": d.get("counts", {}),
            "axes": axes,
            "briefing": sum(1 for i in items if i.get("score", 0) >= th),
            "top_score": max((i.get("score", 0) for i in items), default=0),
            "glp1": sum(glp1_axes.values()),
            "glp1_axes": glp1_axes,
            "glp1_briefing": sum(1 for i in items if i.get("glp1") and i.get("score", 0) >= th),
            "sample": bool(d.get("sample")),
        })
    out = {"days": days}
    idx_path = data_dir / "index.json"
    if site is None and idx_path.exists():
        try:
            site = json.loads(idx_path.read_text(encoding="utf-8")).get("site")
        except json.JSONDecodeError:
            site = None
    if site:
        out["site"] = site
    idx_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
