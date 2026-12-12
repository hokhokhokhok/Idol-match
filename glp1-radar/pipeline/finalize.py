"""수집 항목 + (있으면) AI 결과 → 저장용 항목. run.py와 scripts/annotate.py가 같이 쓴다."""
from __future__ import annotations

from . import storage
from .score import score
from .summarize import rule_based_summary


def finalize(it: dict, weights: dict, kw) -> dict:
    ai = it.get("ai")
    if isinstance(it.get("marker_groups"), list):  # 저장본을 다시 처리할 때
        it["marker_groups"] = {g: [] for g in it["marker_groups"]}
    s = score(it, weights)
    summary = ai or rule_based_summary(it, kw)
    it.update(
        {
            "axis": s["axis"],
            "score": s["score"],
            "score_breakdown": s["breakdown"],
            "reference_only": s["reference_only"],
            "ai_gated": s["gated"],
            "models": sorted(set(s["models"]) - ({"cell", "organoid", "ex_vivo", "animal", "human"} if summary.get("study_design") in ("review", "commentary") else set())),
            "marker_groups": s["marker_groups"],
            "summary_ko": summary["summary_ko"],
            "abstract_ko": summary.get("abstract_ko", ""),
            "conditions": summary["conditions"],
            "key_findings": summary["key_findings"],
            "implication": summary["implication"],
            "study_design": summary.get("study_design") or it.get("study_design", "other"),
            "weight_independent": s["weight_independent"],
            "head_to_head": s["head_to_head"],
            "comparison": summary["comparison"],
            "actives": summary["actives"],
            "next_experiment": summary["next_experiment"],
            "ai_relevance": ai.get("relevance") if ai else None,
            "basis": "abstract_only" if ai else "rule_only",
        }
    )
    if ai and ai.get("drugs") is not None:
        it["drugs"] = ai["drugs"]
    it.pop("ai", None)
    return storage.public_item(it)
