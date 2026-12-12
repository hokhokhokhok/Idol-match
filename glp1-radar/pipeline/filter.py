"""축별 키워드 필터·제외 규칙·규칙 기반 태깅."""
from __future__ import annotations

from .keywords import Keywords


def rule_design(it: dict) -> str:
    pts = {p.lower() for p in it.get("pub_types", [])}
    if it.get("type") == "trial":
        return "trial_registration"
    if it.get("evidence") == "commentary" or pts & {"comment", "letter", "editorial"}:
        return "commentary"
    if pts & {"review", "systematic review", "meta-analysis"}:
        return "review"
    if pts & {"randomized controlled trial", "clinical trial, phase iii", "clinical trial, phase ii"}:
        return "rct"
    if "case reports" in pts:
        return "case_report"
    m = it.get("models", [])
    for tag, design in (("human", "observational"), ("ex_vivo", "ex_vivo"), ("organoid", "in_vitro"), ("cell", "in_vitro"), ("animal", "animal")):
        if tag in m:
            return design
    return "other"


def tag_and_filter(items: list[dict], kw: Keywords) -> tuple[list[dict], dict]:
    kept: list[dict] = []
    stats = {"no_axis": 0, "excluded": 0}
    for it in items:
        text = kw.clean(it.get("match_text") or f"{it.get('title', '')} {it.get('abstract', '')}")
        axes = kw.match_axes(text)
        if not axes:
            stats["no_axis"] += 1
            continue
        if kw.is_excluded(text):
            stats["excluded"] += 1
            continue
        it["axes_matched"] = sorted(axes)
        it["title_axes"] = sorted(kw.match_axes(it.get("title", "")))
        it["axis_evidence"] = axes
        it["models"] = kw.model_tags(text)
        if it.get("type") == "trial" and "human" not in it["models"]:
            it["models"].append("human")  # 임상시험은 사람 대상
        it["marker_groups"] = kw.marker_groups(text)
        it["drugs"] = kw.drugs(text)
        # 지나가듯 한 번 언급한 GLP-1은 약물 태그로 보지 않는다 (제목에 있거나 본문 2회 이상일 때만)
        if it["drugs"] and not kw.drugs(it.get("title", "")) and kw.mention_count(text, "glp1") < 2:
            it["drugs"] = []
        flags = kw.design_flags(text)
        it["weight_independent"] = "yes" if flags["weight_independent"] else "unclear"
        it["head_to_head"] = flags["head_to_head"]
        it["study_design"] = rule_design(it)
        if it["study_design"] in ("review", "commentary"):
            it["models"] = []  # 리뷰·논평의 세포·환자 언급은 실험 모델이 아니다
        kept.append(it)
    return kept, stats
