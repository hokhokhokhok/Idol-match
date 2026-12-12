"""관련도 점수(100점). weights.json 배점을 따르고, AI가 준 축·모델·신규성 판단이 있으면 반영한다."""
from __future__ import annotations


def primary_axis(item: dict, weights: dict) -> str:
    ai_axis = (item.get("ai") or {}).get("axis")
    if ai_axis in weights["axis"]:
        return ai_axis
    matched = item.get("axes_matched") or []
    if not matched:
        return ""
    return max(matched, key=lambda a: (weights["axis"].get(a, 0), -ord(a[0])))


def score(item: dict, weights: dict) -> dict:
    ai = item.get("ai") or {}
    axis = primary_axis(item, weights)
    axis_pts = weights["axis"].get(axis, 0)

    models = set(item.get("models") or [])
    if ai.get("model_category") and ai["model_category"] != "none":
        models.add(ai["model_category"])
    model_pts = max((weights["model"].get(m, 0) for m in models), default=0)
    design = ai.get("study_design") or item.get("study_design")
    if design in ("review", "commentary"):
        model_pts = 0  # 리뷰·논평은 직접 실험이 아니므로 모델 점수 없음

    groups = set((item.get("marker_groups") or {}).keys())
    groups.update(g for g in ai.get("marker_groups", []) if g in weights["marker"]["groups"])
    marker_pts = min(weights["marker"]["cap"], sum(weights["marker"]["groups"].get(g, 0) for g in groups))

    evidence_pts = weights["evidence"].get(item.get("evidence", ""), 0)

    nov_max = weights["novelty"]["max"]
    if "novelty" in ai:
        novelty_pts = max(0, min(nov_max, int(ai["novelty"])))
    else:
        novelty_pts = weights["novelty"]["default_without_ai"]

    bonus_cfg = weights.get("bonus", {})
    h2h = ai.get("head_to_head", item.get("head_to_head", False))
    wi = ai.get("weight_independent", item.get("weight_independent", "unclear")) == "yes"
    bonus_pts = (bonus_cfg.get("head_to_head", 0) if h2h else 0) + (bonus_cfg.get("weight_independent", 0) if wi else 0)

    req = (weights.get("briefing_requires_axes") or {}).get("axes")
    title_pts = 0
    if set(item.get("title_axes") or []) & set(req or weights["axis"].keys()):
        title_pts = (weights.get("title_match") or {}).get("points", 0)
    bonus_pts += title_pts

    total = int(min(100, axis_pts + model_pts + marker_pts + evidence_pts + novelty_pts + bonus_pts))
    rule_total = total
    blend = (weights.get("ai_blend") or {}).get("weight", 0)
    if blend and "relevance" in ai:
        total = int(round((1 - blend) * total + blend * max(0, min(100, int(ai["relevance"])))))
    gate = weights.get("ai_gate", {}).get("min_relevance")
    gated = gate is not None and "relevance" in ai and int(ai["relevance"]) < gate
    reference_only = bool(req) and not (set(item.get("axes_matched") or []) & set(req))
    if gated or reference_only:
        total = min(total, weights["briefing_threshold"] - 1)
    return {
        "axis": axis,
        "score": total,
        "gated": gated,
        "reference_only": reference_only,
        "breakdown": {
            "axis": axis_pts,
            "model": model_pts,
            "marker": marker_pts,
            "evidence": evidence_pts,
            "novelty": novelty_pts,
            "bonus": bonus_pts,
            "rule_total": rule_total,
            "ai_relevance": ai.get("relevance"),
        },
        "head_to_head": bool(h2h),
        "weight_independent": "yes" if wi else ai.get("weight_independent", item.get("weight_independent", "unclear")),
        "models": sorted(models),
        "marker_groups": sorted(groups),
    }


def prescore(item: dict, weights: dict) -> int:
    """AI 호출 전 우선순위용 점수 (AI 결과 없이 계산). 핵심 축 항목을 일반 피부노화 항목보다 항상 앞에 둔다."""
    s = score({k: v for k, v in item.items() if k != "ai"}, weights)
    return s["score"] + (0 if s["reference_only"] else 1000)
