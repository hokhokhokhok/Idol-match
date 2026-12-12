"""Claude API로 초록·메타데이터만 입력해 한국어 요약·실험 조건 추출·축/신규성 판단을 받는다.

- 본문은 넣지 않는다 (제목·초록·메타데이터만).
- 구조화 출력(JSON schema)으로 항목당 한 번 호출.
- ANTHROPIC_API_KEY 등 자격 증명이 없거나 호출이 실패하면 규칙 기반 결과로 대체한다.
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

NONE = "명시 없음"

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary_ko": {"type": "string", "description": "한 줄 한국어 요약, 40자 이내"},
        "abstract_ko": {"type": "string", "description": "초록 한글 요약 3~5문장: 배경·방법(모델·대상·용량)·주요 결과(수치)·결론"},
        "conditions": {
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "실험 모델 (예: NHDF 2D 배양, 재구성 피부, ex vivo 피부, db/db 마우스, 비만 환자 RCT)"},
                "cell_line": {"type": "string", "description": "세포주·세포 종류"},
                "drug_dose": {"type": "string", "description": "약물과 농도/용량 (예: liraglutide 100 nM)"},
                "duration": {"type": "string", "description": "처리·투약 기간"},
                "media": {"type": "string", "description": "배지 조건: glucose mM / FBS %"},
                "markers": {"type": "array", "items": {"type": "string"}, "description": "결과에서 측정한 마커"},
                "weight_loss": {"type": "string", "description": "감량 크기·속도 (예: -15% / 24주, -8 kg / 12주). 해당 없으면 명시 없음"},
                "donor": {"type": "string", "description": "공여자 나이·성별·계대 등"},
                "readouts": {"type": "array", "items": {"type": "string"}, "description": "측정법 (qPCR, western, ELISA, 조직염색, 초음파, 3D 영상 등)"},
            },
            "required": ["model", "cell_line", "drug_dose", "duration", "media", "markers", "weight_loss", "donor", "readouts"],
            "additionalProperties": False,
        },
        "key_findings": {"type": "array", "items": {"type": "string"}, "description": "핵심 결과 2개, 각 80자 이내"},
        "implication": {"type": "string", "description": "우리 연구에 주는 시사점 1줄"},
        "axis": {"type": "string", "enum": ["A", "B", "C", "D", "E", "F"]},
        "model_category": {"type": "string", "enum": ["cell", "organoid", "ex_vivo", "animal", "human", "none"]},
        "marker_groups": {
            "type": "array",
            "items": {"type": "string", "enum": ["COL", "MMP", "SIRT1", "SENESCENCE", "ENERGY"]},
        },
        "study_design": {"type": "string", "enum": ["rct", "observational", "case_report", "pharmacovigilance", "in_vitro", "ex_vivo", "animal", "review", "commentary", "trial_registration", "other"]},
        "weight_independent": {"type": "string", "enum": ["yes", "no", "unclear", "not_applicable"], "description": "약물 효과를 감량 효과와 분리했는가 (pair-fed·weight-matched 대조, 감량 없는 세포·조직 처리 등)"},
        "comparison": {
            "type": "object",
            "properties": {
                "intervention": {"type": "string"},
                "comparator": {"type": "string", "description": "GLP-1과 비교한 다른 감량 방식(식이 제한, 수술 등). 없으면 명시 없음"},
                "skin_outcome": {"type": "string", "description": "비교한 피부·모발·지방 결과"},
                "direction": {"type": "string", "enum": ["glp1_worse", "similar", "glp1_better", "unclear", "not_applicable"]},
            },
            "required": ["intervention", "comparator", "skin_outcome", "direction"],
            "additionalProperties": False,
        },
        "actives": {"type": "array", "items": {"type": "string"}, "description": "GLP-1 약물 외에 시험된 성분·소재·화합물"},
        "next_experiment": {"type": "string", "description": "우리 팀이 해볼 구체적 후속 실험 1줄"},
        "novelty": {"type": "integer", "description": "신규성·사업성 0~15"},
        "relevance": {"type": "integer", "description": "우리 연구와의 종합 관련도 0~100"},
    },
    "required": [
        "summary_ko", "abstract_ko", "conditions", "key_findings", "implication", "axis",
        "model_category", "marker_groups", "study_design", "weight_independent", "comparison",
        "actives", "next_experiment", "novelty", "relevance",
    ],
    "additionalProperties": False,
}


def build_system_prompt(settings: dict, kw) -> str:
    axes = "\n".join(f"- {k}. {a.name}: {a.question}" for k, a in kw.axes.items())
    return f"""당신은 피부과학·화장품 소재 연구팀의 문헌 모니터링 담당 연구원이다.
매일 수집된 논문·프리프린트·임상시험의 제목, 초록, 메타데이터만 보고 팀이 빠르게 훑어볼 수 있게 정리한다.

## 팀의 연구
{settings['research_context']}

## 연구 축
{axes}

## 작성 규칙
- 근거는 제공된 초록과 메타데이터뿐이다. 초록에 없는 수치·조건은 지어내지 말고 "{NONE}"이라고 쓴다.
- summary_ko: 무엇을 했고 무엇을 찾았는지 한국어 한 줄, 40자 이내.
- abstract_ko: 초록을 한국어로 3~5문장 요약한다. 배경 1문장, 방법(모델·대상 수·용량·기간), 주요 결과(방향과 수치), 저자 결론 순서. 초록 문장을 그대로 번역하지 말고 요약한다. 초록이 없으면 제목과 메타데이터로 1문장만 쓰고 "초록 없음"을 밝힌다.
- conditions: 실험 설계 벤치마크용이다. 세포주, 약물 농도, 처리 기간, 배지(glucose mM / FBS %), 측정 마커를 초록에 나온 그대로 옮긴다. 임상시험이면 model에 대상자, drug_dose에 투약 용량, duration에 기간을 쓴다.
- key_findings: 핵심 결과 2개. 방향(증가/감소)과 수치가 있으면 포함.
- implication: 팀의 실험(NHDF 당·혈청 제한, 피부조직 배양, GLP-1RA 처리, COL/MMP/SIRT1/노화 마커)에 어떻게 쓸 수 있는지 한 줄. 관련이 약하면 약하다고 솔직히 쓴다.
- axis: 가장 잘 맞는 연구 축 하나.
- model_category: 주된 실험 모델. cell(2D 세포), organoid(오가노이드·재구성 피부), ex_vivo(피부조직 배양), animal, human(사람 대상 연구·임상), none(리뷰·논평 등).
- marker_groups: 결과에 실제로 나온 마커 묶음. COL(콜라겐), MMP, SIRT1, SENESCENCE(p16·p21·노화), ENERGY(AMPK·mTOR·NAD+).
- conditions.weight_loss: 감량 크기와 속도(%·kg, 기간). 감량량이 다르면 피부 차이가 약물 때문인지 감량 때문인지 알 수 없으므로 꼭 확인한다.
- study_design: rct, observational(코호트·단면), case_report, pharmacovigilance(FAERS 등 이상사례 신고 분석 — 인과 아님), in_vitro, ex_vivo, animal, review, trial_registration(등록 정보), other.
- weight_independent: 약물 효과를 감량 효과와 분리했으면 yes (pair-fed·weight-matched 대조군, 감량이 없는 세포·조직 직접 처리, 피부·지방세포 GLP-1R 발현 근거). 감량과 섞여 있으면 no, 판단 불가면 unclear, 약물과 무관하면 not_applicable.
- comparison: GLP-1 투약과 다른 감량 방식(식이 제한, 비만대사수술 등)을 한 연구 안에서 비교했을 때만 채운다. direction은 피부·모발·지방 결과가 GLP-1 쪽에서 더 나쁘면 glp1_worse, 비슷하면 similar, 더 좋으면 glp1_better, 판단 불가면 unclear. 비교가 없으면 comparator는 "{NONE}", direction은 not_applicable.
- actives: GLP-1 약물 외에 시험한 성분·화장품 원료·건기식 소재·화합물(예: NMN, resveratrol, 펩타이드 이름). 없으면 빈 배열.
- next_experiment: 이 결과를 보고 팀이 NHDF·재구성 피부·ex vivo 피부 모델에서 해볼 구체적인 후속 실험 1줄(조건·마커 포함). 관련이 약하면 빈 문자열.
- novelty(0~15): 신규 기전, 경쟁사 제품·특허 단서, 협업 후보 연구자일수록 높게. 흔한 반복 연구나 리뷰는 낮게.
- relevance(0~100): 팀의 핵심 질문에 직접 답할수록 높게.
- 모든 문자열은 한국어로 쓰되 유전자·약물·세포주 이름은 원문 표기를 유지한다."""


def _user_content(item: dict) -> str:
    meta = {
        "source": item.get("source"),
        "type": item.get("type"),
        "title": item.get("title"),
        "journal": item.get("journal"),
        "published": item.get("published"),
        "publication_types": item.get("pub_types", []),
        "trial_status": item.get("trial_status"),
        "rule_based_axes": item.get("axes_matched"),
    }
    abstract = item.get("abstract") or "(초록 없음)"
    return f"<metadata>\n{json.dumps(meta, ensure_ascii=False)}\n</metadata>\n<abstract>\n{abstract}\n</abstract>"


def _clean(data: dict) -> dict:
    data["summary_ko"] = (data.get("summary_ko") or "").strip()
    data["abstract_ko"] = (data.get("abstract_ko") or "").strip()
    c = data.get("conditions") or {}
    for k in ("model", "cell_line", "drug_dose", "duration", "media", "weight_loss", "donor"):
        c[k] = (c.get(k) or "").strip() or NONE
    c["markers"] = [m for m in c.get("markers", []) if m and m != NONE]
    c["readouts"] = [m for m in c.get("readouts", []) if m and m != NONE]
    comp = data.get("comparison") or {}
    for k in ("intervention", "comparator", "skin_outcome"):
        comp[k] = (comp.get(k) or "").strip() or NONE
    comp.setdefault("direction", "not_applicable")
    data["comparison"] = comp
    data["head_to_head"] = comp["comparator"] != NONE and comp["direction"] != "not_applicable"
    data["actives"] = [a.strip() for a in data.get("actives", []) if a and a.strip() and a.strip() != NONE][:10]
    data["next_experiment"] = (data.get("next_experiment") or "").strip()
    data.setdefault("study_design", "other")
    data.setdefault("weight_independent", "unclear")
    data["conditions"] = c
    data["key_findings"] = [f for f in data.get("key_findings", []) if f][:3]
    data["novelty"] = max(0, min(15, int(data.get("novelty", 0))))
    data["relevance"] = max(0, min(100, int(data.get("relevance", 0))))
    return data


class Summarizer:
    def __init__(self, settings: dict, kw):
        import anthropic  # 지연 import: --no-ai 실행 시 SDK 없이도 동작

        self.anthropic = anthropic
        self.client = anthropic.Anthropic(max_retries=3)
        self.cfg = settings["ai"]
        self.system = build_system_prompt(settings, kw)

    def summarize_one(self, item: dict) -> dict | None:
        a = self.anthropic
        kwargs = dict(
            model=self.cfg["model"],
            max_tokens=8000,
            system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": _user_content(item)}],
            output_config={
                "effort": self.cfg.get("effort", "low"),
                "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
            },
        )
        try:
            if self.cfg.get("refusal_fallback", True):
                resp = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                )
            else:
                resp = self.client.messages.create(**kwargs)
        except a.RateLimitError as e:
            log.warning("rate limit, 규칙 기반으로 대체: %s (%s)", item["id"], e)
            return None
        except a.APIStatusError as e:
            log.warning("API 오류 %s: %s (%s)", e.status_code, item["id"], e.message)
            return None
        except a.APIConnectionError as e:
            log.warning("API 연결 실패: %s (%s)", item["id"], e)
            return None

        if resp.stop_reason == "refusal":
            log.warning("모델이 거절함: %s", item["id"])
            return None
        if resp.stop_reason == "max_tokens":
            log.warning("max_tokens 도달: %s", item["id"])
            return None
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            return _clean(json.loads(text))
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            log.warning("JSON 파싱 실패 %s: %s", item["id"], e)
            return None

    def summarize_many(self, items: list[dict]) -> int:
        ok = 0
        with ThreadPoolExecutor(max_workers=max(1, int(self.cfg.get("concurrency", 4)))) as ex:
            for item, res in zip(items, ex.map(self.summarize_one, items)):
                if res:
                    item["ai"] = res
                    ok += 1
        return ok


def rule_based_summary(item: dict, kw) -> dict:
    """AI 없이 카드에 보여줄 최소 정보."""
    labels = kw.raw.get("model_labels", {})
    markers = sorted({m for hits in (item.get("marker_groups") or {}).values() for m in hits})
    return {
        "summary_ko": "",
        "abstract_ko": "",
        "conditions": {
            "model": ", ".join(labels.get(m, m) for m in item.get("models", [])) or NONE,
            "cell_line": NONE,
            "drug_dose": ", ".join(item.get("drugs", [])) or NONE,
            "duration": NONE,
            "media": NONE,
            "markers": markers,
            "weight_loss": NONE,
            "donor": NONE,
            "readouts": [],
        },
        "key_findings": [],
        "implication": "",
        "study_design": item.get("study_design", "other"),
        "comparison": {"intervention": NONE, "comparator": NONE, "skin_outcome": NONE, "direction": "unclear" if item.get("head_to_head") else "not_applicable"},
        "actives": [],
        "next_experiment": "",
    }
