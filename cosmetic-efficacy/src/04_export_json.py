"""4단계: 화면용 JSON 내보내기.

web/scores.json : 성분별 기본정보 + 효능별 {V,E,R,M,T,G,count,top_pmids[5]} (+필터용 플래그)
web/scores.js   : 같은 내용을 window.CE_DATA 로 감싼 파일.
                  브라우저는 file:// 로 연 페이지에서 fetch()로 JSON을 못 읽기 때문에
                  index.html은 이 파일을 <script>로 불러온다.
최종 점수는 화면에서 가중치로 다시 계산한다.
"""
from __future__ import annotations

import datetime as dt
import json
import sys

from common import DATA, WEB, connect, load_config, load_focus, load_keywords


def r3(x):
    return None if x is None else round(float(x), 3)


def main():
    print("[4단계] JSON 내보내기")
    cfg = load_config(ask=False)
    kw = load_keywords()
    con = connect()
    WEB.mkdir(parents=True, exist_ok=True)

    syn = {}
    for r in con.execute("SELECT ingredient_id, synonym FROM synonyms ORDER BY rowid"):
        syn.setdefault(r[0], []).append(r[1])
    scores = {}
    for s in con.execute("SELECT * FROM scores"):
        scores.setdefault(s["ingredient_id"], {})[s["effect"]] = s
    hits_pmids = {}
    for h in con.execute("SELECT ingredient_id, pmids FROM hits"):
        hits_pmids.setdefault(h[0], set()).update(p for p in (h[1] or "").split(",") if p)
    years = {r[0]: r[1] for r in con.execute("SELECT pmid, year FROM papers WHERE year IS NOT NULL")}

    top_all = set()
    ingredients = []
    # 기본 선별기는 기본 목록 + 오토파지 추가 성분만 (라이브러리 성분은 효능 2개만 수집해 autophagy 화면 전용)
    for ing in con.execute("SELECT * FROM ingredients WHERE excluded=0 AND origin<>'library' ORDER BY id"):
        iid = ing["id"]
        eff = {}
        for e, s in scores.get(iid, {}).items():
            if e not in kw:
                continue  # 중점 탐색 축은 autophagy.js로 따로 내보냄
            top = [p for p in (s["top_pmids"] or "").split(",") if p]
            top_all.update(top)
            eff[e] = {"V": r3(s["V"]), "E": r3(s["E"]), "R": r3(s["R"]), "M": r3(s["M"]), "T": r3(s["T"]),
                      "G": r3(s["G"]), "count": s["count"], "n": s["n_papers"], "top_pmids": top,
                      "rct": s["has_rct"], "human": s["has_human"], "n_rct": s["n_rct"], "n_human": s["n_human"], "recent": s["has_recent"],
                      "mech": json.loads(s["mech"] or "{}")}
        ycount = {}
        for p in hits_pmids.get(iid, ()):
            y = years.get(p)
            if y:
                ycount[y] = ycount.get(y, 0) + 1
        ingredients.append({
            "id": iid, "name_ko": ing["name_ko"] or "", "inci": ing["inci"] or "", "cas": ing["cas"] or "",
            "function": ing["cosing_function"] or "", "notified": ing["is_notified"],
            "notified_effect": ing["notified_effect"] or "", "notified_dose": ing["notified_dose"] or "",
            "restricted": ing["restricted"], "synonyms": syn.get(iid, []),
            "years": dict(sorted(ycount.items())), "effects": eff,
        })

    papers = {}
    top_all = list(top_all)
    for i in range(0, len(top_all), 900):
        chunk = top_all[i:i + 900]
        for p in con.execute("SELECT pmid, year, pub_types, title FROM papers WHERE pmid IN (%s)"
                             % ",".join("?" * len(chunk)), chunk):
            types = [t for t in (p["pub_types"] or "").split("|") if t and t != "Journal Article"]
            rt = "Retracted Publication" in types
            types = [t for t in types if t != "Retracted Publication"]
            papers[p["pmid"]] = {"y": p["year"], "t": p["title"] or "", "pt": ", ".join(types[:2]),
                                 **({"rt": 1} if rt else {})}

    data = {
        "generated": dt.datetime.now().isoformat(timespec="minutes"),
        "effects": list(kw),
        "weights": cfg["weights"],
        "keywords": kw,
        "recent_from": dt.date.today().year - 4,
        "ingredients": ingredients,
        "papers": papers,
    }
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (WEB / "scores.json").write_text(text, encoding="utf-8")
    (WEB / "scores.js").write_text("window.CE_DATA=" + text + ";\n", encoding="utf-8")
    with_data = sum(1 for i in ingredients if i["effects"])
    print(f"  - 성분 {len(ingredients):,}개 (효능 데이터 있음 {with_data:,}), 대표 논문 {len(papers):,}편")
    print(f"  - web/scores.json, web/scores.js ({len(text) / 1e6:.1f} MB)")
    export_focus(con, cfg, syn, scores)
    con.close()


# ---------------------------------------------------------------- 중점 탐색(오토파지) 화면용
CONTEXT_EFFECTS = ["미백", "항노화", "항산화", "항염"]  # 지도 축·보조 지표로 함께 싣는 기본 효능
DIRECT_TERMS = ("melanophagy", "melanosome degradation")


def export_focus(con, cfg, syn, scores):
    import importlib
    focus = load_focus()
    kw_main = load_keywords()
    if not focus:
        return
    fetch = importlib.import_module("02_fetch_pubmed")
    queries = {(r[0], r[1]): r[2] for r in con.execute("SELECT ingredient_id, effect, query FROM hits")}

    def pack(s, iid, e):
        return {"V": r3(s["V"]), "E": r3(s["E"]), "R": r3(s["R"]), "M": r3(s["M"]), "T": r3(s["T"]),
                "G": r3(s["G"]), "c": s["count"], "n": s["n_papers"],
                "top": [p for p in (s["top_pmids"] or "").split(",") if p],
                "rct": s["n_rct"], "hu": s["n_human"], "rc": s["has_recent"],
                "mech": json.loads(s["mech"] or "{}")}

    ings, top_all = [], set()
    for ing in con.execute("SELECT * FROM ingredients WHERE excluded=0 ORDER BY id"):
        iid = ing["id"]
        sc = scores.get(iid, {})
        # 0건 축은 싣지 않음(화면에서 0점으로 처리) — 파일 크기 절약
        ax = {a: pack(sc[a], iid, a) for a in focus if a in sc and sc[a]["count"]}
        ctx = {e: pack(sc[e], iid, e) for e in CONTEXT_EFFECTS if e in sc and sc[e]["count"]}
        if not ax and ing["origin"] == "library":
            continue  # 라이브러리 성분 중 오토파지 3축 논문이 하나도 없는 것
        for d in list(ax.values()) + list(ctx.values()):
            top_all.update(d["top"])
        # 검색식은 '성분명 블록 AND 축 식 AND 필터'라서 성분명 블록만 싣고 화면에서 조립(파일 크기 절약)
        qb = next((queries[(iid, e)].split(" AND ")[0] for e in list(focus) + CONTEXT_EFFECTS
                   if queries.get((iid, e))), "")
        mel = ax.get("멜라노파지", {}).get("mech", {})
        ings.append({"id": iid, "ko": ing["name_ko"] or "", "inci": ing["inci"] or "", "cas": ing["cas"] or "",
                     "fn": ing["cosing_function"] or "", "notified": ing["is_notified"],
                     "nEff": ing["notified_effect"] or "", "restricted": ing["restricted"],
                     "syn": syn.get(iid, [])[:8], "ax": ax, "ctx": ctx, "qb": qb, "origin": ing["origin"] or "seed",
                     "direct": max((mel.get(t, 0) for t in DIRECT_TERMS), default=0)})

    cands = []
    row = None
    try:
        row = con.execute("SELECT data FROM focus_candidates").fetchone()
    except Exception:  # noqa: BLE001  (5단계를 아직 안 돌린 경우)
        pass
    if row:
        cands = json.loads(row[0])
        for c in cands[:300]:
            top_all.update(c["pmids"][:5])
    axis_meta = []
    totals = {}
    try:
        totals = {r[0]: r[1] for r in con.execute("SELECT axis, count FROM focus_query")}
    except Exception:  # noqa: BLE001
        pass
    for a, spec in focus.items():
        axis_meta.append({"key": a, "en": spec.get("en", a), "desc": spec.get("desc", ""),
                          "query": fetch.effect_query(spec), "mech": spec.get("mech", []),
                          "total": totals.get(a)})

    papers = {}
    top_all = list(top_all)
    for i in range(0, len(top_all), 900):
        chunk = top_all[i:i + 900]
        for p in con.execute("SELECT pmid, year, pub_types, title FROM papers WHERE pmid IN (%s)"
                             % ",".join("?" * len(chunk)), chunk):
            types = [t for t in (p["pub_types"] or "").split("|") if t and t != "Journal Article"]
            rt = "Retracted Publication" in types
            types = [t for t in types if t != "Retracted Publication"]
            papers[p["pmid"]] = {"y": p["year"], "t": p["title"] or "", "pt": ", ".join(types[:2]),
                                 **({"rt": 1} if rt else {})}

    xcheck = None
    xp = DATA / "xcheck.json"   # tools/xcheck_refs.py 결과(있으면 화면에 검증 요약 표시)
    if xp.exists():
        xcheck = json.loads(xp.read_text(encoding="utf-8"))
    data = {"generated": dt.datetime.now().isoformat(timespec="minutes"), "axes": axis_meta,
            "context": CONTEXT_EFFECTS, "weights": cfg["weights"], "recent_from": dt.date.today().year - 4,
            "filter": fetch.FOCUS_FILTER, "skin_filter": fetch.SKIN_FILTER,
            "ctx_query": {e: fetch.effect_query(kw_main[e]) for e in CONTEXT_EFFECTS if e in kw_main}, "ingredients": ings, "papers": papers, "candidates": cands[:300],
            "xcheck": xcheck}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (WEB / "autophagy.js").write_text("window.AP_DATA=" + text + ";\n", encoding="utf-8")
    print(f"  - web/autophagy.js: 성분 {len(ings):,}개, 문헌 발굴 후보 {len(cands):,}개 ({len(text) / 1e6:.1f} MB)")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
