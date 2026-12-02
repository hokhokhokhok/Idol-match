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

from common import WEB, connect, load_config, load_keywords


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
    for ing in con.execute("SELECT * FROM ingredients WHERE excluded=0 ORDER BY id"):
        iid = ing["id"]
        eff = {}
        for e, s in scores.get(iid, {}).items():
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
            papers[p["pmid"]] = {"y": p["year"], "t": p["title"] or "", "pt": ", ".join(types[:2])}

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
    con.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
