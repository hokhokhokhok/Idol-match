"""축별 키워드 필터·제외 규칙·규칙 기반 태깅."""
from __future__ import annotations

from .keywords import Keywords


def tag_and_filter(items: list[dict], kw: Keywords) -> tuple[list[dict], dict]:
    kept: list[dict] = []
    stats = {"no_axis": 0, "excluded": 0}
    for it in items:
        text = it.get("match_text") or f"{it.get('title', '')} {it.get('abstract', '')}"
        axes = kw.match_axes(text)
        if not axes:
            stats["no_axis"] += 1
            continue
        if kw.is_excluded(text):
            stats["excluded"] += 1
            continue
        it["axes_matched"] = sorted(axes)
        it["axis_evidence"] = axes
        it["models"] = kw.model_tags(text)
        it["marker_groups"] = kw.marker_groups(text)
        it["drugs"] = kw.drugs(text)
        kept.append(it)
    return kept, stats
