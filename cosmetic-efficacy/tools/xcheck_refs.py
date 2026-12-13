"""참고문헌 교차 검증: web/autophagy.js에 실린 PMID를 PubMed 원문(esummary)과 대조한다.

- 없는 PMID, 제목 불일치, 연도 불일치, 철회(Retracted Publication) 여부를 확인
- 철회 논문은 DB의 pub_types에 표시 → 4단계를 다시 돌리면 화면에서 줄을 긋고 '철회'로 표시
- 요약은 data/xcheck.json (화면 '읽는 법'에 표시), 상세는 data/xcheck_detail.json

실행:  python tools/xcheck_refs.py  &&  python src/04_export_json.py
"""
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import DATA, WEB, connect, load_config  # noqa: E402

cfg = load_config(ask=False)
papers = json.loads((WEB / "autophagy.js").read_text(encoding="utf-8")[len("window.AP_DATA="):].rstrip().rstrip(";"))["papers"]
ids = list(papers)
norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())  # noqa: E731
res = {}
for i in range(0, len(ids), 200):
    chunk = ids[i:i + 200]
    q = {"db": "pubmed", "id": ",".join(chunk), "retmode": "json", "tool": "cosmetic-efficacy",
         "email": cfg["ncbi_email"]}
    if cfg.get("ncbi_api_key"):
        q["api_key"] = cfg["ncbi_api_key"]
    for t in range(4):
        try:
            data = urllib.request.urlopen("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                                          urllib.parse.urlencode(q).encode(), timeout=60).read()
            r = json.loads(data)["result"]
            break
        except Exception as e:  # noqa: BLE001
            print("재시도", e)
            time.sleep(2 + 3 * t)
    else:
        sys.exit("PubMed 응답 없음")
    for pm in chunk:
        res[pm] = r.get(pm, {})
    print(f"\r  {min(i + 200, len(ids)):,}/{len(ids):,}", end="")
    time.sleep(0.15)
print()

out = {"missing": [], "title": [], "year": [], "retracted": []}
for pm, p in papers.items():
    s = res.get(pm) or {}
    if not s or "error" in s:
        out["missing"].append(pm)
        continue
    lt, ot = norm(s.get("title")), norm(p["t"])
    if not (lt.startswith(ot[:60]) or ot.startswith(lt[:60])):
        out["title"].append([pm, p["t"][:120], s.get("title", "")[:120]])
    ys = {int(m) for m in re.findall(r"\d{4}", " ".join(s.get(k, "") or "" for k in ("pubdate", "epubdate", "sortpubdate")))}
    if p["y"] and ys and p["y"] not in ys:
        out["year"].append([pm, p["y"], sorted(ys)])
    if "retracted publication" in [x.lower() for x in s.get("pubtype", [])]:
        out["retracted"].append([pm, p["t"][:120]])

con = connect()
for pm, _ in out["retracted"]:
    row = con.execute("SELECT pub_types FROM papers WHERE pmid=?", (pm,)).fetchone()
    t = (row[0] if row else "") or ""
    if "Retracted Publication" not in t:
        con.execute("UPDATE papers SET pub_types=? WHERE pmid=?", ((t + "|Retracted Publication").strip("|"), pm))
con.commit()

summary = {"date": dt.date.today().isoformat(), "total": len(papers), **{k: len(v) for k, v in out.items()}}
(DATA / "xcheck.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
(DATA / "xcheck_detail.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("교차 검증:", summary)
