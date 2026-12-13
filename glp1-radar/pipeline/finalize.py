"""수집 항목 + (있으면) AI 결과 → 저장용 항목. run.py와 scripts/annotate.py가 같이 쓴다."""
from __future__ import annotations

import re

from . import storage
from .score import score
from .summarize import rule_based_summary


# GLP-1 계열 약물·기전을 직접 다루는지. 메인 화면·메일은 이 항목만 보여 주고, 나머지는 '배경 문헌'으로 뺀다.
GLP1_RE = re.compile(
    r"glp-?1|glucagon-like peptide|incretin|semaglutide|tirzepatide|liraglutide|dulaglutide|exenatide|exendin|"
    r"retatrutide|orforglipron|cagrilintide|cagrisema|survodutide|mazdutide|amycretin|ecnoglutide|pemvidutide|"
    r"ozempic|wegovy|mounjaro|zepbound|saxenda|rybelsus|인크레틴|세마글루타이드|티르제파타이드|리라글루타이드|위고비|마운자로",
    re.I,
)


def is_glp1(it: dict) -> bool:
    if it.get("drugs"):
        return True
    text = " ".join(str(it.get(k) or "") for k in ("title", "abstract", "summary_ko", "abstract_ko"))
    return bool(GLP1_RE.search(text))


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
    it["glp1"] = is_glp1(it)
    return storage.public_item(it)
