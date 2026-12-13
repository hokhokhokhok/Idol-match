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


# 오젬픽 페이스: 얼굴(볼륨·지방·처짐)을 다루는지, 그리고 개선 수단(시술·소재)을 다루는지
FACE_RE = re.compile(
    r"ozempic face|facial|\bfaces?\b|midface|\bcheeks?\b|jowl|nasolabial|\btemples?\b|periorbital|tear trough|"
    r"lipoatroph|오젬픽 페이스|얼굴|안면|중안면|볼살|팔자|지방위축",
    re.I,
)
FACE_SOLUTION_RE = re.compile(
    r"filler|필러|fat graft|지방 ?이식|lipofilling|biostimul|바이오스티뮬|\bPLLA\b|\bPDLLA\b|\bCaHA\b|hydroxyapatite|polycaprolactone|"
    r"\bPCL\b|polynucleotide|\bPDRN\b|\bPN\b|exosome|엑소좀|radiofrequency|고주파|\bHIFU\b|ultrasound lift|microneedl|"
    r"thread lift|실리프팅|adipogen|지방생성|\bADSC|지방유래|dWAT|skin booster|스킨부스터|collagen stimul|콜라겐 생성|SofWave",
    re.I,
)


def face_flags(it: dict) -> tuple[bool, bool]:
    text = " ".join(str(it.get(k) or "") for k in ("title", "abstract", "summary_ko", "abstract_ko"))
    face = bool(FACE_RE.search(text))
    return face, face and bool(FACE_SOLUTION_RE.search(text))


def apply_face_bonus(it: dict, weights: dict) -> None:
    """GLP-1 관련 얼굴 연구에 가산점 (한 번만). 게이트·참고용 상한은 그대로 지킨다."""
    b = weights.get("bonus", {}).get("ozempic_face", 0)
    bd = it.setdefault("score_breakdown", {})
    if not b or not (it.get("glp1") and it.get("face")) or "ozempic_face" in bd:
        return
    total = min(100, int(it.get("score", 0)) + b)
    if it.get("ai_gated") or it.get("reference_only"):
        total = min(total, weights["briefing_threshold"] - 1)
    bd["ozempic_face"] = total - int(it.get("score", 0))
    it["score"] = total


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
    it["face"], it["face_solution"] = face_flags(it)
    apply_face_bonus(it, weights)
    return storage.public_item(it)
