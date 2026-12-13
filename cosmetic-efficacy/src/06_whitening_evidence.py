"""6단계: 실제 미백 효능 근거 확인 + 차별화 지표.

동시 출현 점수(3단계)는 '같은 논문에 나왔다'는 뜻일 뿐이라, 여기서는 각 성분의 미백 논문 초록을
문장 단위로 읽어 '이 성분이 멜라닌·티로시나제·색소를 줄였다'는 결과 문장이 있는지 확인한다.

  - 효능 문장: 성분명(또는 제목이 이 성분인 논문) + 감소 동사 + 색소 지표가 한 문장에 있는 경우
  - 실험 수준: 인체 > 동물·3D 피부 > 세포 > 효소(버섯 티로시나제·도킹)  (논문마다 가장 높은 수준 1개)
  - 반대 근거: '성분에 의한 색소침착'(부작용) 또는 '멜라닌 증가'(백모·백반 연구)만 있는 논문
  - 차별화: 기존 고시 미백 원료가 아님 + 미백 논문이 아직 적음(레드오션 아님) + 비(非)티로시나제 기전(오토파지·멜라노파지)

결과는 wh_evidence 테이블(성분별 JSON)에 저장하고 4단계가 autophagy.js에 싣는다.
규칙 기반 문장 분류라서 '근거 후보 문장'을 찾아 주는 것이지 효능 판정이 아니다. 원문 확인 필수.
"""
from __future__ import annotations

import json
import math
import re
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import connect  # noqa: E402

DOWN = r"(?:inhibit\w*|reduc\w*|decreas\w*|suppress\w*|attenuat\w*|down-?regulat\w*|lower\w*|diminish\w*|" \
       r"ameliorat\w*|improv\w*|lighten\w*|whiten\w*|depigment\w*|block\w*|abolish\w*|prevent\w*|fad\w*|brighten\w*)"
UP = r"(?:increas\w*|stimulat\w*|enhanc\w*|promot\w*|up-?regulat\w*|induc\w*|accelerat\w*)"
PIG = r"(?:melanin\w*|melanogen\w*|melanosom\w*|tyrosinase|pigment\w*|melasma|m?MASI|dark spots?|lentig\w*|freckl\w*|" \
      r"skin tone|lightness|L\*|MITF|TRP-?[12]|DCT|hyperpigment\w*|ITA)"
RE_DOWN = re.compile(rf"\b{DOWN}\b[^.;]{{0,90}}\b{PIG}|\b{PIG}[^.;]{{0,60}}\b(?:was|were|is|are)?\s*{DOWN}\b|"
                     rf"anti-?melanogen\w*|depigmenting|(?:skin-?)?(?:whitening|lightening) (?:effect|activit|agent|efficacy)",
                     re.I)
RE_UP = re.compile(rf"\b{UP}\b[^.;]{{0,60}}\b(?:melanin|melanogenesis|pigmentation|tyrosinase|repigment\w*)", re.I)
RE_ADVERSE = re.compile(r"induced (?:hyper)?pigmentation|after (?:avoiding|discontinu\w*|withdraw\w*|stopping)|pigmentation (?:induced|caused) by|ochronosis|"
                        r"(?:hyper)?pigmentation (?:as|was) (?:an? )?(?:adverse|side)|drug-induced", re.I)
RE_CONTROL = re.compile(r"positive control|reference (?:compound|inhibitor|standard)|as a control", re.I)
RE_AUTO = re.compile(r"autophag\w*|melanophag\w*|melanosome degradation|LC3|lysosom\w*|ATG\d", re.I)

RE_HUMAN = re.compile(r"\b(?:volunteers?|participants?|healthy subjects|split-face|half-face|double-blind|"
                      r"placebo|randomi[sz]ed|m?MASI|melanin index|clinical (?:trial|study|efficacy)|"
                      r"\d+ (?:women|subjects|men|females|adults|patients)|patients (?:with|were|received|treated)|"
                      r"human (?:subjects|skin in vivo))\b", re.I)
RE_OFFTOPIC = re.compile(r"\b(?:tooth|teeth|dental|enamel|dentin\w*|orthodont\w*|hair dye|wool|textile|food browning|"
                         r"fruit browning|browning of)\b", re.I)
RE_COMBO = re.compile(r"\b(?:combin\w*|containing|plus|with)\b", re.I)
# 성분명 바로 뒤/앞에 붙으면 '이 성분 자체'가 아니라 유도체·제형·공정 이름인 경우
AFTER_BAD = re.compile(r"^[\s-]*(?:esters?|derivatives?|conjugat\w*|analogu?e?s?|based|loaded|coated|nanoparticles?|NPs|"
                       r"carbon dots|atoms?|mustard|gel|column|extraction|chromatograph\w*|codoped|dioxide|moiet\w*|"
                       r"scaffolds?|groups?|hybrids?|modified|grafted|polymers?|membranes?|glycosides?|dimers?|"
                       r"amides?|salts? of|-?[a-z]+yl\b)", re.I)
BEFORE_BAD = re.compile(r"(?:\b\w+(?:yl|ate|oyl)\s|N-|\bpoly-?|[\w,']-|\d-)$", re.I)
RE_VIVO = re.compile(r"\b(?:mice|mouse|guinea pigs?|zebrafish|rats?|in vivo|reconstructed|3D|three-dimensional|"
                     r"skin equivalents?|ex vivo|MelanoDerm|explants?|pigmented (?:epidermis|skin model)|swine|pig skin)\b", re.I)
RE_CELL = re.compile(r"\b(?:B16\w*|melanocytes?|MNT-?1|melan-a|cells|cell line|in vitro|keratinocytes?)\b", re.I)
RE_ENZ = re.compile(r"mushroom tyrosinase|tyrosinase (?:activity|inhibit\w*)|docking|IC50|cell-free", re.I)
CLINICAL_TYPES = ("Clinical Trial", "Randomized Controlled Trial", "Controlled Clinical Trial", "Clinical Study")

LEVELS = ["인체", "동물·3D", "세포", "효소"]
LEVEL_W = {"인체": 3.0, "동물·3D": 1.2, "세포": 0.4, "효소": 0.15}
SATURATION_N = 400       # 미백 논문이 이 정도면 '레드오션'(포화도 1)
NICHE_MAX = 150          # 핵심 후보: 미백 논문 이 수 이하
SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def name_regex(names):
    names = sorted({n.strip() for n in names if n and len(n.strip()) >= 4}, key=len, reverse=True)
    if not names:
        return None
    return re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(n) for n in names[:40]) + r")(?![\w-])", re.I)


def named_in(s, rx):
    """성분 자체를 가리키는 언급이 있는지(유도체·공정 이름 제외)."""
    for m in rx.finditer(s):
        if AFTER_BAD.match(s[m.end():m.end() + 25]) or BEFORE_BAD.search(s[max(0, m.start() - 25):m.start()]):
            continue
        return True
    return False


def classify(title, abstract, types, rx):
    """논문 1편 → (수준 or None, 효능 문장, 반대근거 종류, 오토파지 언급)"""
    title = title or ""
    text = abstract or ""
    if RE_OFFTOPIC.search(title + " " + text[:600]):
        return None, None, None, False, False
    in_title = named_in(title, rx) and bool(re.search(PIG + "|whiten|lighten", title, re.I))
    sents = [title] + SPLIT.split(text)
    pos, up, adverse, auto = [], False, False, False
    for s in sents:
        named = named_in(s, rx)
        if not (named or in_title):
            continue
        if named and RE_CONTROL.search(s) and not in_title:
            continue
        if named and RE_ADVERSE.search(s):
            adverse = True
            continue
        if RE_DOWN.search(s):
            pos.append(s.strip())
            if RE_AUTO.search(s):
                auto = True
        elif named and RE_UP.search(s):
            up = True
    if not pos:
        return None, None, ("adverse" if adverse else "up" if up else None), False, False
    if "Review" in types and not any(t in types for t in CLINICAL_TYPES):
        return "리뷰", pos[0], None, auto, False
    blob = title + " " + text
    if any(t in types for t in CLINICAL_TYPES) or RE_HUMAN.search(blob):
        lvl = "인체"
    elif RE_VIVO.search(blob):
        lvl = "동물·3D"
    elif RE_CELL.search(blob):
        lvl = "세포"
    elif RE_ENZ.search(blob):
        lvl = "효소"
    else:
        lvl = "세포"
    # 결론에 가까운(뒤쪽) 문장 중 성분명이 들어간 것을 대표 문장으로
    best = next((s for s in reversed(pos) if named_in(s, rx)), pos[-1])
    combo = lvl == "인체" and bool(RE_COMBO.search(best)) and not in_title
    return lvl, best, None, auto, combo


def main():
    con = connect()
    con.execute("CREATE TABLE IF NOT EXISTS wh_evidence (ingredient_id INTEGER PRIMARY KEY, data TEXT)")
    con.execute("DELETE FROM wh_evidence")
    syn = {}
    for r in con.execute("SELECT ingredient_id, synonym FROM synonyms"):
        syn.setdefault(r[0], []).append(r[1])
    hits = {}
    for r in con.execute("SELECT ingredient_id, effect, count, pmids FROM hits WHERE count>0"):
        hits.setdefault(r[0], {})[r[1]] = (r[2], [p for p in (r[3] or "").split(",") if p])
    rows = con.execute("SELECT * FROM ingredients WHERE excluded=0").fetchall()
    out, n_done = 0, 0
    for ing in rows:
        iid = ing["id"]
        h = hits.get(iid, {})
        if "미백" not in h and "멜라노파지" not in h:
            continue
        rx = name_regex([ing["inci"], *syn.get(iid, [])])
        if rx is None:
            continue
        pmids = list(dict.fromkeys(h.get("미백", (0, []))[1] + h.get("멜라노파지", (0, []))[1]))
        per = {lv: [] for lv in LEVELS}
        reviews, adverse, up, auto_p = 0, 0, 0, 0
        for i in range(0, len(pmids), 900):
            chunk = pmids[i:i + 900]
            for p in con.execute("SELECT pmid, year, pub_types, title, abstract FROM papers WHERE pmid IN (%s)"
                                 % ",".join("?" * len(chunk)), chunk):
                lvl, sent, neg, auto, combo = classify(p["title"], p["abstract"], p["pub_types"] or "", rx)
                if lvl == "리뷰":
                    reviews += 1
                elif lvl:
                    per[lvl].append((p["year"] or 0, p["pmid"], sent, combo))
                    auto_p += auto
                elif neg == "adverse":
                    adverse += 1
                elif neg == "up":
                    up += 1
        n = {lv: len(per[lv]) for lv in LEVELS}
        pos_total = sum(n.values())
        n_done += 1
        if not pos_total and not adverse:
            continue
        # 복합 처방 인체 연구(이 성분 단독 효과인지 불분명)는 절반만 반영
        raw = sum(LEVEL_W[lv] * sum(0.5 if x[3] else 1 for x in per[lv]) for lv in LEVELS)
        eff = 100 * (1 - math.exp(-raw / 4))
        top = next((lv for lv in LEVELS if n[lv]), "")
        wc = h.get("미백", (0, []))[0]
        mel_c = h.get("멜라노파지", (0, []))[0]
        auto_c = h.get("오토파지", (0, []))[0] + h.get("선택적 오토파지", (0, []))[0]
        notified_wh = bool(ing["is_notified"] and "미백" in (ing["notified_effect"] or ""))
        novelty = 1 - min(1.0, math.log1p(wc) / math.log1p(SATURATION_N))
        mech = min(1.0, 0.25 * math.log2(1 + mel_c) + 0.1 * math.log2(1 + auto_c) + (0.4 if auto_p else 0))
        diff = 100 * (0.45 * novelty + 0.30 * (0 if notified_wh else 1) + 0.25 * mech)
        idx = (max(eff, 0.01) ** 0.6) * (max(diff, 0.01) ** 0.4)
        core = (top in ("인체", "동물·3D") and not notified_wh and wc <= NICHE_MAX
                and not ing["restricted"] and adverse < max(1, pos_total))
        ex = []
        for lv in LEVELS:
            for y, pm, s, cb in sorted(per[lv], key=lambda x: (x[3], -x[0]))[:2 if lv in ("인체", "동물·3D") else 1]:
                ex.append({"lv": lv, "p": pm, "y": y, "s": s[:320], **({"cb": 1} if cb else {})})
        data = {"n": n, "combo": sum(x[3] for x in per["인체"]), "rev": reviews, "adv": adverse, "up": up, "autoP": auto_p, "eff": round(eff, 1),
                "diff": round(diff, 1), "idx": round(idx, 1), "top": top, "wc": wc, "core": core,
                "ex": ex[:5]}
        con.execute("INSERT INTO wh_evidence VALUES (?,?)", (iid, json.dumps(data, ensure_ascii=False)))
        out += 1
    con.commit()
    print(f"6단계 미백 근거 확인: {n_done:,}개 성분 초록 확인 → 효능 문장 있는 성분 {out:,}개")
    rows = [(json.loads(d), i) for i, d in con.execute("SELECT ingredient_id, data FROM wh_evidence")]
    core = [r for r in rows if r[0]["core"]]
    print(f"  - 핵심 후보(인체·동물/3D 근거 + 비고시 + 미백 논문 {NICHE_MAX}편 이하): {len(core)}개")


if __name__ == "__main__":
    main()
