"""3단계: 점수 계산.

성분 i · 효능 c 마다 (모두 0~1, G만 -0.5~1)
  V 문헌량   = log(1+count) 의 효능 내 min-max
  E 근거수준 = 논문별 근거점수 평균 / 5
               RCT·Clinical Trial·Meta-Analysis 5 / Review 1 / 인체(human skin, volunteers, ex vivo…) 4
               / 동물(MeSH Animals, mice, rats) 3 / 세포(in vitro, cell line, keratinocyte) 2 / 분류불가 2
  R 최신성   = 최근 5년 논문 비율 (count>200이면 별도 검색한 정확한 건수 사용)
  M 기전적합 = 제목·초록·MeSH에 mech 키워드가 1개 이상 나온 논문 비율
  T 주제집중 = 제목에 성분명(INCI·동의어)이 나오는 논문 비율 — 성분이 '지나가듯' 언급된 논문과 구분
  E·R·M·T는 논문 수가 적을수록 효능 평균 쪽으로 수축: x' = (n·x + 5·평균)/(n+5)
  G 규제     = 고시+효능일치 1.0 > 사용제한 -0.5 > CosIng Function 일치 0.5 > 해당없음 0 (앞 조건 우선)
  S = 100 × Σ(w·x)/Σw, x∈{V,E,R,M,T,G} (가중치는 config.yaml),  D(발굴) = 100 × (0.5R+0.5M) × (1−V)
count < 3 은 '근거부족'(S, D 없음).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import re
import sys

from common import DATA, connect, load_all_keywords, load_config

THIS_YEAR = dt.date.today().year
RECENT_FROM = THIS_YEAR - 4
MIN_COUNT = 3
SHRINK_K = 5  # 수축 강도: 논문 5편 분량의 '평균값'을 섞음

RE_HUMAN = re.compile(r"human skin|volunteer|ex vivo|healthy subjects|split-face|participants|"
                      r"double-blind|placebo", re.I)
RE_ANIMAL = re.compile(r"\b(mice|mouse|murine|rats?|guinea pigs?|rabbits?|zebrafish|hairless)\b", re.I)
RE_CELL = re.compile(r"in vitro|cell line|keratinocyte|fibroblast|melanocyte|b16|hacat|cells\b", re.I)
NOTIFIED_ALIAS = {"탈모": "두피탈모", "두피": "두피탈모", "주름개선": "주름", "미백개선": "미백"}


def evidence(p) -> tuple[int, bool, bool]:
    """(점수, RCT 여부, 인체 여부)"""
    pt = (p["pub_types"] or "").lower()
    text = f"{p['title'] or ''} {p['abstract'] or ''}"
    mesh = (p["mesh"] or "").lower().split("|")
    if "randomized controlled trial" in pt or "clinical trial" in pt or "meta-analysis" in pt:
        return 5, True, True
    if "review" in pt:
        return 1, False, False
    if RE_HUMAN.search(text) or (("clinical study" in pt or "observational study" in pt) and "humans" in mesh):
        return 4, False, True
    if "animals" in mesh or RE_ANIMAL.search(text):
        return 3, False, False
    return 2, False, False  # 세포 실험 및 분류 불가


def name_pattern(names):
    """제목에 성분명(INCI·동의어)이 나오는지 검사할 정규식."""
    alts = []
    for n in names:
        n = re.sub(r"\([^)]*\)", " ", n or "")
        n = " ".join(n.split())
        if len(n) >= 3:
            alts.append(re.escape(n).replace("\\ ", r"[\s\-]+"))
    if not alts:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(sorted(set(alts), key=len, reverse=True)) + r")(?![A-Za-z0-9])", re.I)


def mech_patterns(words):
    pats = {}
    for w in words:
        flags = 0 if (w.isupper() and len(w) <= 4) else re.I  # SOD, Wnt 같은 짧은 약어는 대소문자 구분
        pats[w] = re.compile(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])", flags)
    return pats


def regulatory(ing, effect, cosing_words) -> float:
    effs = [NOTIFIED_ALIAS.get(e.strip(), e.strip()) for e in (ing["notified_effect"] or "").split(",") if e.strip()]
    fn = (ing["cosing_function"] or "").upper()
    # 우선순위: 고시+효능일치 1.0 → 사용제한 -0.5 → CosIng Function 일치 0.5 → 0
    if ing["is_notified"] and effect in effs:
        return 1.0
    if ing["restricted"]:
        return -0.5
    if any(w.upper() in fn for w in cosing_words if w):
        return 0.5
    return 0.0


SCORES_DDL = """
DROP TABLE IF EXISTS scores;
CREATE TABLE scores (
    ingredient_id INTEGER, effect TEXT,
    V REAL, E REAL, R REAL, M REAL, T REAL, G REAL,
    S REAL, D REAL, count INTEGER, n_papers INTEGER, insufficient INTEGER,
    has_rct INTEGER, has_human INTEGER, n_rct INTEGER, n_human INTEGER, has_recent INTEGER,
    mech TEXT, top_pmids TEXT,
    PRIMARY KEY (ingredient_id, effect));
"""


def main():
    print("[3단계] 점수 계산")
    cfg = load_config(ask=False)
    w = cfg["weights"]
    wsum = sum(w.values()) or 1.0
    kw = load_all_keywords()
    con = connect()

    ings = {r["id"]: r for r in con.execute("SELECT * FROM ingredients WHERE excluded=0")}
    hits = [h for h in con.execute("SELECT * FROM hits") if h["ingredient_id"] in ings and h["effect"] in kw]
    if not hits:
        print("  - 수집된 데이터가 없습니다. 2단계를 먼저 실행하세요.")
        return
    syn = {}
    for r in con.execute("SELECT ingredient_id, synonym FROM synonyms"):
        syn.setdefault(r[0], []).append(r[1])
    name_pats = {iid: name_pattern([ing["inci"]] + syn.get(iid, [])) for iid, ing in ings.items()}

    needed = set()
    for h in hits:
        needed.update(p for p in (h["pmids"] or "").split(",") if p)
    papers = {}
    needed = list(needed)
    for i in range(0, len(needed), 900):
        chunk = needed[i:i + 900]
        for p in con.execute("SELECT * FROM papers WHERE pmid IN (%s)" % ",".join("?" * len(chunk)), chunk):
            if p["year"] is None and not p["title"]:
                continue  # 빈 행
            ev, rct, human = evidence(p)
            papers[p["pmid"]] = {"year": p["year"], "ev": ev, "rct": rct, "human": human,
                                 "title": p["title"] or "", "mesh": p["mesh"] or "",
                                 "text": f"{p['title'] or ''} {p['abstract'] or ''}"}

    logc = {}
    for h in hits:
        logc.setdefault(h["effect"], []).append(math.log1p(h["count"] or 0))
    vrange = {e: (min(v), max(v)) for e, v in logc.items()}
    mech_pats = {e: mech_patterns(kw[e].get("mech", [])) for e in kw}

    # 1차: 원시값
    raw = []
    for h in hits:
        e, ing = h["effect"], ings[h["ingredient_id"]]
        count = h["count"] or 0
        lo, hi = vrange[e]
        V = (math.log1p(count) - lo) / (hi - lo) if hi > lo else 0.0
        ps = [(pid, papers[pid]) for pid in (h["pmids"] or "").split(",") if pid in papers]
        n = len(ps)
        r = {"h": h, "e": e, "ing": ing, "count": count, "n": n, "V": V,
             "E": None, "R": None, "M": None, "T": None, "nR": n,
             "mech": {}, "rct": 0, "human": 0, "top": [], "recent": 0}
        if n:
            r["E"] = sum(p["ev"] for _, p in ps) / n / 5
            if count > n and h["recent_count"] is not None:
                r["R"], r["nR"] = h["recent_count"] / count, count
            else:
                yrs = [p for _, p in ps if p["year"]]
                r["R"] = sum(1 for p in yrs if p["year"] >= RECENT_FROM) / len(yrs) if yrs else 0.0
            m_hit = 0
            for _, p in ps:
                found = [k for k, pat in mech_pats[e].items() if pat.search(p["text"]) or pat.search(p["mesh"])]
                m_hit += bool(found)
                for k in found:
                    r["mech"][k] = r["mech"].get(k, 0) + 1
            r["M"] = m_hit / n
            r["recent"] = int((h["recent_count"] or 0) > 0 or any((p["year"] or 0) >= RECENT_FROM for _, p in ps))
            pat = name_pats.get(ing["id"])
            r["T"] = sum(1 for _, p in ps if pat and pat.search(p["title"])) / n
            r["rct"] = sum(1 for _, p in ps if p["rct"])
            r["human"] = sum(1 for _, p in ps if p["human"])
            # 대표 논문: 제목에 성분명이 있는 논문 우선 → 근거수준 → 최신
            r["top"] = [pid for pid, p in sorted(
                ps, key=lambda x: (-(bool(pat and pat.search(x[1]["title"]))), -x[1]["ev"], -(x[1]["year"] or 0)))[:5]]
        raw.append(r)

    # 2차: 논문 수가 적을수록 효능 평균 쪽으로 당김 (x' = (n·x + k·평균)/(n+k))
    means = {}
    for e in vrange:
        for f in ("E", "R", "M", "T"):
            vals = [r[f] for r in raw if r["e"] == e and r[f] is not None and r["count"] >= MIN_COUNT]
            means[(e, f)] = sum(vals) / len(vals) if vals else 0.0

    def shrink(r, f):
        x = r[f]
        n = r["nR"] if f == "R" else r["n"]
        if x is None:
            return 0.0
        return (n * x + SHRINK_K * means[(r["e"], f)]) / (n + SHRINK_K)

    con.executescript(SCORES_DDL)
    out_rows = []
    for r in raw:
        e, ing, count = r["e"], r["ing"], r["count"]
        V = r["V"]
        E, R, M, T = (shrink(r, f) for f in ("E", "R", "M", "T"))
        G = regulatory(ing, e, kw[e].get("cosing", []))
        insufficient = int(count < MIN_COUNT)
        if insufficient:
            S = D = None
        else:
            S = 100 * (w["V"] * V + w["E"] * E + w["R"] * R + w["M"] * M + w["T"] * T + w["G"] * G) / wsum
            D = 100 * (0.5 * R + 0.5 * M) * (1 - V)
        con.execute("INSERT INTO scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ing["id"], e, V, E, R, M, T, G, S, D, count, r["n"], insufficient,
                     int(r["rct"] > 0), int(r["human"] > 0), r["rct"], r["human"], r["recent"],
                     json.dumps(r["mech"], ensure_ascii=False), ",".join(r["top"])))
        out_rows.append({"id": ing["id"], "name_ko": ing["name_ko"], "inci": ing["inci"], "effect": e,
                         "count": count, "V": V, "E": E, "R": R, "M": M, "T": T, "G": G, "S": S, "D": D,
                         "n_rct": r["rct"], "n_human": r["human"],
                         "notified": ing["notified_effect"] or "", "restricted": ing["restricted"]})
    con.commit()
    report(out_rows, w)
    con.close()


def report(rows, w):
    lines = []
    p = lines.append
    p(f"점수 리포트  ({dt.datetime.now():%Y-%m-%d %H:%M})   가중치 " + " ".join(f"{k}={v}" for k, v in w.items()))
    p("※ 점수는 '효능 키워드와 같은 논문에 함께 나온 정도'이지 효능 입증이 아닙니다. 실험 후보 선별용.")
    effects = sorted({r["effect"] for r in rows}, key=lambda e: list(load_all_keywords()).index(e))
    for e in effects:
        rs = [r for r in rows if r["effect"] == e]
        scored = sorted([r for r in rs if r["S"] is not None], key=lambda r: -r["S"])
        p("")
        p(f"■ {e}: 조합 {len(rs)} / 점수 산출 {len(scored)} / 근거부족(count<{MIN_COUNT}) {len(rs) - len(scored)}")
        p(f"  {'순위':>3} {'성분':<28} {'논문':>6} {'V':>5} {'E':>5} {'R':>5} {'M':>5} {'T':>5} {'G':>5} {'점수':>6} {'발굴':>6}")
        for i, r in enumerate(scored[:15], 1):
            name = (r["name_ko"] or r["inci"])[:14]
            p(f"  {i:>3} {name:<{28 - sum(1 for c in name if ord(c) > 0x3000)}} {r['count']:>6} {r['V']:5.2f} {r['E']:5.2f} "
              f"{r['R']:5.2f} {r['M']:5.2f} {r['T']:5.2f} {r['G']:5.1f} {r['S']:6.1f} {r['D']:6.1f}")
        disc = sorted(scored, key=lambda r: -r["D"])[:5]
        p("  발굴 상위: " + ", ".join(f"{(r['name_ko'] or r['inci'])}({r['D']:.0f})" for r in disc))

    # 검증: 고시 미백·주름 원료가 상위 5% 안에 드는가
    p("")
    p("■ 검증: 고시 원료가 해당 효능 상위 5% 안에 드는가")
    for e in ("미백", "주름"):
        rs = sorted([r for r in rows if r["effect"] == e and r["S"] is not None], key=lambda r: -r["S"])
        if not rs:
            continue
        cutoff = max(1, math.ceil(len(rs) * 0.05))
        notified = [r for r in rows if r["effect"] == e and e in (r["notified"] or "")]
        inside = 0
        p(f"  [{e}] 점수 산출 {len(rs)}개, 상위 5% = {cutoff}위 이내")
        for r in notified:
            rank = next((i for i, x in enumerate(rs, 1) if x["id"] == r["id"]), None)
            if rank is None:
                p(f"    - {r['name_ko'] or r['inci']}: 근거부족(count={r['count']})")
                continue
            ok = rank <= cutoff
            inside += ok
            p(f"    {'✔' if ok else '✘'} {r['name_ko'] or r['inci']}: {rank}위 (상위 {100 * rank / len(rs):.1f}%)")
        if notified:
            p(f"    → {inside}/{len(notified)}개가 상위 5% 안")
    text = "\n".join(lines)
    print(text)
    (DATA / "report.txt").write_text(text, encoding="utf-8")
    with open(DATA / "scores_table.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"\n  - 리포트: data/report.txt, 전체 표: data/scores_table.csv")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
