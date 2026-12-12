#!/usr/bin/env python3
"""영업 시연·화면 확인용 데모 데이터 생성기.

  python scripts/make_demo.py --out /tmp/radar-demo --days 21
  cd /tmp/radar-demo/.. && python -m http.server   (web/ 폴더를 같은 위치에 복사해 두면 /web/ 에서 확인)

생성되는 모든 항목은 가상의 샘플이다. 제목에 [SAMPLE]이 붙고 대시보드에 "샘플 데이터" 배너가 뜬다.
실제 data/ 폴더에는 쓰지 말 것.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import storage  # noqa: E402
from pipeline.keywords import Keywords  # noqa: E402
from pipeline.score import score  # noqa: E402

NA = "명시 없음"

# (type, source, evidence, axis, model, markers, drugs, design, wi, comparison(dir, comparator, outcome) | None,
#  actives, title, summary, findings, implication, next, conditions)
T = [
    ("paper", "pubmed", "peer_reviewed", "A", "cell", ["COL", "MMP", "SIRT1", "SENESCENCE"], ["liraglutide"], "in_vitro", "yes", None, [],
     "Liraglutide restores collagen synthesis in dermal fibroblasts under glucose restriction",
     "리라글루타이드, 당 제한 NHDF 콜라겐 회복", ["COL1A1·COL3A1 mRNA 증가, MMP1 감소", "SIRT1 회복·p16 감소 — AMPK 억제제로 소실"],
     "당 제한 NHDF + liraglutide 설계와 같은 조건 — 농도·시간 벤치마크", "1 mM glucose/1% FBS에서 liraglutide 10–100 nM 48 h, Compound C 병용으로 AMPK 의존성 확인",
     {"model": "NHDF 2D", "cell_line": "NHDF (계대 4–6)", "drug_dose": "liraglutide 10–100 nM", "duration": "48 h", "media": "glucose 1 mM / FBS 1%", "markers": ["COL1A1", "COL3A1", "MMP1", "SIRT1", "p16"], "weight_loss": NA, "donor": "여성 30대 공여자", "readouts": ["qPCR", "western"]}),
    ("paper", "pubmed", "peer_reviewed", "B", "human", ["COL"], ["semaglutide"], "observational", "no", ("glp1_worse", "very low calorie diet", "얼굴 지방 부피·피부 탄력"), [],
     "Facial soft-tissue changes after semaglutide versus diet-induced weight loss",
     "세마글루타이드 감량, 식이 감량보다 얼굴 볼륨↓", ["kg당 얼굴 지방 부피 감소가 세마글루타이드군에서 더 큼", "진피 두께는 두 군 모두 감소, 차이 없음"],
     "감량 방식별 차이가 '지방 볼륨'에서 나타남 — 진피보다 dWAT·지방 표적 소재 근거", "재구성 피부에 지방세포 공배양 모델을 추가해 GLP-1RA 처리 시 지방세포 크기·adiponectin 측정",
     {"model": "비만 성인 120명 전향 코호트", "cell_line": NA, "drug_dose": "semaglutide 2.4 mg 주 1회", "duration": "24주", "media": NA, "markers": ["피부 탄력", "얼굴 지방 부피"], "weight_loss": "-14% vs -11% / 24주", "donor": NA, "readouts": ["3D 얼굴 영상", "피부 초음파", "cutometer"]}),
    ("paper", "pubmed", "peer_reviewed", "E", "human", [], ["semaglutide", "tirzepatide"], "pharmacovigilance", "no", None, [],
     "Hair loss reports with GLP-1 receptor agonists in a pharmacovigilance database",
     "GLP-1RA 탈모 신고, 여성·급감량에서 높음", ["semaglutide·tirzepatide 탈모 신고 비율 상승", "급속 감량 여성에서 신호 강함 — 휴지기 탈모 양상"],
     "건기식(단백질·철·아연) 병용 소구점 근거 — 인과는 아님", "모유두세포에 영양 제한 배지 + liraglutide 처리 후 증식·ALP 측정",
     {"model": "이상사례 신고 데이터베이스", "cell_line": NA, "drug_dose": NA, "duration": NA, "media": NA, "markers": [], "weight_loss": NA, "donor": NA, "readouts": ["불균형 분석(ROR)"]}),
    ("preprint", "biorxiv", "preprint", "A", "organoid", ["COL", "MMP", "SIRT1"], ["tirzepatide"], "in_vitro", "yes", None, ["NMN"],
     "Tirzepatide preserves dermal collagen in a full-thickness skin model under nutrient deprivation",
     "티르제파타이드, 영양 결핍 재구성 피부 콜라겐 보존", ["procollagen I·SIRT1 보존, MMP3 감소", "NMN 병용 시 효과 증대"],
     "재구성 피부 영양 결핍 모델 설계 참고 — NMN 경쟁 소재 신호", "재구성 피부에 FBS 0.5% 72 h + 후보 소재, procollagen I ELISA",
     {"model": "full-thickness 재구성 피부", "cell_line": "NHDF + NHEK", "drug_dose": "tirzepatide 100 nM, NMN 500 μM", "duration": "7일", "media": "glucose 2 mM / FBS 0.5%", "markers": ["procollagen I", "SIRT1", "MMP3"], "weight_loss": NA, "donor": NA, "readouts": ["ELISA", "H&E", "IHC"]}),
    ("preprint", "medrxiv", "preprint", "B", "ex_vivo", ["COL", "MMP", "ELASTIC"], [], "ex_vivo", "not_applicable", None, [],
     "Ex vivo skin explants after massive weight loss show altered collagen architecture",
     "대량 감량 후 피부 조직, 콜라겐·엘라스틴 감소", ["COL1A1·elastin 감소, MMP1 증가", "감량 속도가 빠를수록 변화 큼"],
     "급격 감량 대조군 피부의 표현형 — ex vivo 비교 기준점", "수술 후 피부 explant에 liraglutide 처리군 추가, ELN·FBN1 qPCR",
     {"model": "ex vivo 피부 explant", "cell_line": NA, "drug_dose": NA, "duration": "5일 배양", "media": "DMEM / FBS 10%", "markers": ["COL1A1", "elastin", "MMP1"], "weight_loss": "-35% / 18개월 (수술)", "donor": "비만대사수술 환자 12명", "readouts": ["qPCR", "SHG 현미경"]}),
    ("paper", "pubmed", "peer_reviewed", "B", "animal", ["ADIPO", "SENESCENCE"], ["semaglutide"], "animal", "yes", ("glp1_worse", "pair-fed caloric restriction", "dWAT 두께·피부 노화세포"), [],
     "Semaglutide versus pair-fed restriction on dermal white adipose tissue in obese mice",
     "같은 감량에서도 세마글루타이드가 dWAT 더 감소", ["pair-fed 대비 dWAT 두께 추가 감소", "p21 양성 섬유아세포 증가"],
     "체중 독립적 약물 효과 근거 — 핵심 질문에 직접 답함", "NHDF·지방전구세포 공배양에 semaglutide 처리, p21·PPARG 측정",
     {"model": "식이 비만 마우스", "cell_line": NA, "drug_dose": "semaglutide 10 nmol/kg/일", "duration": "4주", "media": NA, "markers": ["dWAT 두께", "p21", "PPARG"], "weight_loss": "-18% 두 군 동일", "donor": NA, "readouts": ["조직염색", "qPCR"]}),
    ("paper", "pubmed", "peer_reviewed", "C", "cell", ["COL", "SENESCENCE", "ENERGY"], [], "in_vitro", "not_applicable", None, ["resveratrol"],
     "Serum starvation drives senescence-like changes in dermal fibroblasts via mTOR",
     "혈청 결핍, NHDF 노화 유사 변화 유도", ["SA-β-gal·p16·p21 증가, COL1A1 감소", "resveratrol이 일부 회복"],
     "FBS 제한 조건의 기준 데이터 — 0.1% 72 h", "FBS 0.1% 72 h 조건을 양성 대조로 채택, 후보 소재 회복률 비교",
     {"model": "HDF 2D", "cell_line": "HDF", "drug_dose": "resveratrol 10 μM", "duration": "72 h", "media": "FBS 0.1%", "markers": ["SA-β-gal", "p16", "p21", "COL1A1"], "weight_loss": NA, "donor": NA, "readouts": ["SA-β-gal 염색", "qPCR"]}),
    ("paper", "pubmed", "peer_reviewed", "C", "cell", ["ENERGY", "SIRT1"], [], "in_vitro", "not_applicable", None, ["β-hydroxybutyrate"],
     "β-hydroxybutyrate under low glucose activates SIRT1 in human dermal fibroblasts",
     "저당 + 케톤체, NHDF SIRT1 활성", ["β-HB 2 mM이 SIRT1·NAD+ 증가", "저당 조건에서 세포 생존 유지"],
     "GLP-1 사용자 대사 상태를 모사한 배지 조건 후보", "glucose 1 mM + β-HB 2 mM 배지를 추가 조건으로 비교",
     {"model": "NHDF 2D", "cell_line": "NHDF", "drug_dose": "β-HB 0.5–2 mM", "duration": "24–48 h", "media": "glucose 1 mM / FBS 2%", "markers": ["SIRT1", "NAD+"], "weight_loss": NA, "donor": NA, "readouts": ["qPCR", "NAD+ 측정"]}),
    ("paper", "pubmed", "review", "A", "none", [], ["GLP-1(일반)"], "review", "unclear", None, [],
     "GLP-1 receptor agonists and the skin: a narrative review",
     "GLP-1RA와 피부 — 종설", ["피부 GLP-1R 발현 근거 정리", "상처 치유·건선 효과 요약"],
     "배경 자료 — 피부 GLP-1R 발현 문헌 출처로 활용", "",
     {"model": NA, "cell_line": NA, "drug_dose": NA, "duration": NA, "media": NA, "markers": [], "weight_loss": NA, "donor": NA, "readouts": []}),
    ("trial", "clinicaltrials", "clinical_trial", "B", "human", [], ["semaglutide"], "trial_registration", "unclear", ("unclear", "lifestyle intervention", "피부 탄력·얼굴 볼륨"), [],
     "Skin Quality and Body Composition During Semaglutide Treatment",
     "세마글루타이드 피부 탄력·체성분 임상 (모집 중)", ["1차: 피부 탄력·진피 두께", "2차: DXA 체성분·얼굴 부피"],
     "결과 공개 시 핵심 근거 — 추적 대상", "",
     {"model": "비만 성인 RCT", "cell_line": NA, "drug_dose": "semaglutide 2.4 mg", "duration": "52주", "media": NA, "markers": ["피부 탄력", "진피 두께"], "weight_loss": NA, "donor": NA, "readouts": ["cutometer", "초음파", "DXA"]}),
    ("paper", "pubmed", "peer_reviewed", "D", "cell", ["COL", "HA", "ELASTIC"], [], "in_vitro", "not_applicable", None, ["palmitoyl tripeptide-1", "centella extract"],
     "Peptide and centella combination upregulates HAS2 and elastin in aged fibroblasts",
     "펩타이드·병풀 조합, 노화 섬유아세포 HAS2·ELN↑", ["HAS2·ELN·COL1A1 증가", "노화 공여자 세포에서 효과 큼"],
     "경쟁 소재 조합 — 탄력·HA 마커 패널 참고", "동일 마커 패널(HAS2·ELN·FBN1)을 당 제한 NHDF에 적용",
     {"model": "노화 HDF 2D", "cell_line": "HDF (60대 공여자)", "drug_dose": "peptide 5 ppm + extract 0.1%", "duration": "72 h", "media": "FBS 2%", "markers": ["HAS2", "ELN", "COL1A1"], "weight_loss": NA, "donor": "60대 여성", "readouts": ["qPCR", "ELISA"]}),
    ("paper", "pubmed", "peer_reviewed", "A", "animal", ["COL"], ["exenatide"], "animal", "yes", None, [],
     "Exendin-4 accelerates diabetic wound healing via fibroblast migration",
     "엑센딘-4, 당뇨 상처 섬유아세포 이동 촉진", ["상처 폐쇄 속도 증가", "섬유아세포 이동·콜라겐 침착 증가"],
     "GLP-1R 직접 작용(체중 무관) 근거 — 피부 효능 가설 지지", "NHDF scratch assay에 liraglutide 처리로 이동성 확인",
     {"model": "db/db 마우스 + HDF", "cell_line": "HDF", "drug_dose": "exendin-4 10 nM", "duration": "14일", "media": "glucose 25 mM", "markers": ["collagen"], "weight_loss": NA, "donor": NA, "readouts": ["상처 면적", "scratch assay"]}),
    ("paper", "pubmed", "peer_reviewed", "F", "human", [], ["GLP-1(일반)"], "observational", "not_applicable", None, ["collagen peptide", "biotin"],
     "Consumer use of beauty supplements among GLP-1 users: a survey",
     "GLP-1 사용자 뷰티 건기식 이용 실태", ["사용자 41%가 피부·모발 건기식 복용", "콜라겐·비오틴 최다"],
     "시장 기회 — GLP-1 동반 건기식 수요 근거", "",
     {"model": "온라인 설문 1,200명", "cell_line": NA, "drug_dose": NA, "duration": NA, "media": NA, "markers": [], "weight_loss": NA, "donor": NA, "readouts": ["설문"]}),
    ("preprint", "biorxiv", "preprint", "B", "cell", ["ADIPO"], ["semaglutide"], "in_vitro", "yes", None, ["ginsenoside Rg3"],
     "GLP-1R signaling in dermal adipocyte progenitors limits adipogenesis",
     "피부 지방전구세포 GLP-1R 신호, 지방생성 억제", ["semaglutide가 PPARG·adiponectin 감소", "ginsenoside Rg3가 지방생성 회복"],
     "얼굴 볼륨 소실 대응 소재 표적 — 지방생성 회복", "ADSC 지방분화 배지에 semaglutide + 후보 소재, Oil Red O 정량",
     {"model": "피부 유래 지방전구세포", "cell_line": "dermal ADSC", "drug_dose": "semaglutide 100 nM", "duration": "10일 분화", "media": "분화 배지 / FBS 10%", "markers": ["PPARG", "adiponectin"], "weight_loss": NA, "donor": NA, "readouts": ["Oil Red O", "qPCR"]}),
]


def build_item(i: int, t: tuple, day: date, kw) -> dict:
    (typ, src, ev, axis, model, mk, drugs, design, wi, comp, actives, title, summ, finds, imp, nxt, cond) = t
    uid = f"demo:{i}"
    ai = {
        "axis": axis, "model_category": model, "marker_groups": mk, "novelty": random.randint(4, 14),
        "weight_independent": wi, "head_to_head": comp is not None,
    }
    item = {
        "id": uid, "source": src, "type": typ, "evidence": ev,
        "title": f"[SAMPLE] {title}", "url": f"https://example.org/sample/{i}",
        "doi": "", "journal": {"pubmed": "Sample Journal of Dermatology", "biorxiv": "biorxiv (cell biology)", "medrxiv": "medrxiv (dermatology)", "clinicaltrials": "ClinicalTrials.gov · RECRUITING · PHASE4"}[src],
        "published": day.isoformat(), "authors": ["Sample A", "Example B"], "affiliation": "Sample University",
        "axes_matched": [axis], "models": [model] if model != "none" else [], "marker_groups": {}, "drugs": drugs, "ai": ai,
    }
    if typ == "trial":
        item["trial_status"] = random.choice(["신규", "업데이트"])
    s = score(item, json.loads((ROOT / "config/weights.json").read_text()))
    item.pop("ai")
    direction, comparator, outcome = comp if comp else ("not_applicable", NA, NA)
    item.update({
        "axis": s["axis"], "score": s["score"], "score_breakdown": s["breakdown"], "models": s["models"], "marker_groups": s["marker_groups"],
        "summary_ko": summ, "conditions": cond, "key_findings": finds, "implication": imp,
        "study_design": design, "weight_independent": wi, "head_to_head": comp is not None,
        "comparison": {"intervention": ", ".join(drugs) or NA, "comparator": comparator, "skin_outcome": outcome, "direction": direction},
        "actives": actives, "next_experiment": nxt, "ai_relevance": s["score"], "basis": "abstract_only",
    })
    return item


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--days", type=int, default=21)
    p.add_argument("--end", default=date.today().isoformat())
    a = p.parse_args(argv)
    out = Path(a.out)
    if out.resolve() == (ROOT / "data").resolve():
        sys.exit("실제 data/ 폴더에는 데모 데이터를 쓰지 마세요")
    random.seed(7)
    kw = Keywords.from_dict(json.loads((ROOT / "config/keywords.json").read_text()))
    settings = json.loads((ROOT / "config/settings.json").read_text())
    weights = json.loads((ROOT / "config/weights.json").read_text())
    end = date.fromisoformat(a.end)
    for n in range(a.days - 1, -1, -1):
        d = end - timedelta(days=n)
        picks = random.sample(range(len(T)), k=random.randint(2, 7))
        items = sorted((build_item(i, T[i], d, kw) for i in picks), key=lambda x: -x["score"])
        counts = {"paper": 0, "preprint": 0, "trial": 0, "patent": 0, "product": 0}
        for it in items:
            counts[it["type"]] += 1
        payload = {
            "date": d.isoformat(), "generated_at": datetime.combine(d, datetime.min.time()).replace(hour=6, minute=41).isoformat() + "+09:00",
            "window": {"start": (d - timedelta(days=2)).isoformat(), "end": d.isoformat()},
            "ai_enabled": True, "ai_model": settings["ai"]["model"], "sample": True, "counts": counts,
            "stats": {"collected": random.randint(900, 1600), "per_source": {"pubmed": random.randint(20, 60), "biorxiv": random.randint(700, 1200), "ctgov": random.randint(2, 9)},
                      "passed_filter": len(items) + random.randint(0, 4), "no_axis": 0, "excluded": random.randint(0, 3), "duplicate_of_past": random.randint(0, 3), "final": len(items), "ai_summarized": len(items)},
            "briefing_threshold": weights["briefing_threshold"],
            "axes": {k: {"name": x.name, "question": x.question} for k, x in kw.axes.items()},
            "model_labels": kw.raw.get("model_labels", {}), "items": items,
        }
        site = {"branding": settings.get("branding", {}), "weights": {k: v for k, v in weights.items() if not k.startswith("_")},
                "sources": ["pubmed", "biorxiv", "ctgov"], "lookback_days": settings["lookback_days"], "ai_model": settings["ai"]["model"]}
        storage.save_day(out, d, payload, site)
    print(f"{a.days}일치 데모 데이터 → {out}")


if __name__ == "__main__":
    main()
