"""0단계: 화장품 단일 성분 라이브러리 받기 (PubChem · EU 화장품 성분 인벤토리).

출처: PubChem 'Cosmetics' 항목에 연결된 화합물
  - NORMAN SLE S13 'EUCOSMETICS' — EU Combined/Revised Inventory of Ingredients Employed in Cosmetic
    Products (2000/2006), DOI:10.5281/zenodo.2624118 (CC-BY 4.0). EU CosIng의 전신 인벤토리.
  - 미국 CIR(Cosmetic Ingredient Review) 안전성 평가 보고서(Int J Toxicol)가 인용된 화장품 성분
구조가 정해진 화합물(=단일 성분)만 PubChem CID로 연결되어 있다.

거르는 기준(단일·유기 저분자, PubMed 검색이 의미 있는 이름):
- 분자식에 C와 H가 있고, 혼합물('.'로 나뉜 분자식)이 아님, 분자량 60~1500
- 대표 이름이 너무 길거나(>45자) 쉼표·숫자가 많은 계통명이면 제외
결과: data/raw/library_eucosmetics.csv (이름, CAS, CID, 분자식, 분자량, PubChem 동의어 원본)
이미 파일이 있으면 건너뜀(--refresh 로 다시 받기).
"""
from __future__ import annotations

import csv
import re
import sys

import requests

from common import RAW, Progress, RateLimiter, with_backoff

OUT = RAW / "library_eucosmetics.csv"
VIEW = "https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/annotations/heading/JSON?heading=Cosmetics&page={}"
PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{}/{}"
CAS_RE = re.compile(r"^\d{2,7}-\d{2}-\d$")
S = requests.Session()
S.headers["User-Agent"] = "cosmetic-efficacy-db/1.0"
LIM = RateLimiter(4.0)


def get_json(url, data=None):
    def call():
        LIM.wait()
        r = S.post(url, data=data, timeout=60) if data else S.get(url, timeout=60)
        if r.status_code in (429, 500, 502, 503, 504):
            raise requests.HTTPError(f"HTTP {r.status_code}")
        r.raise_for_status()
        return r.json()
    return with_backoff(call, what="PubChem", tries=6, retry_on=(requests.RequestException, ValueError))


def name_ok(n: str) -> bool:
    if not n or len(n) > 45 or "," in n or ";" in n:
        return False
    digits = sum(c.isdigit() for c in n)
    return digits / len(n) <= 0.2


def main():
    if OUT.exists() and "--refresh" not in sys.argv:
        print(f"[0단계] 성분 라이브러리: {OUT.name} 이미 있음 (다시 받으려면 --refresh)")
        return
    print("[0단계] 화장품 단일 성분 라이브러리 받기 (PubChem · EU 화장품 성분 인벤토리)")
    first = get_json(VIEW.format(1))["Annotations"]
    pages = first.get("TotalPages", 1)
    cids, names = [], {}
    prog = Progress(pages, label="목록 ")
    for p in range(1, pages + 1):
        ann = first if p == 1 else get_json(VIEW.format(p))["Annotations"]
        for a in ann.get("Annotation", []):
            for c in (a.get("LinkedRecords") or {}).get("CID", []):
                if c not in names:
                    names[c] = a.get("Name", "")
                    cids.append(c)
        prog.step()
    prog.finish()
    print(f"  - 인벤토리 화합물 {len(cids):,}개")

    props = {}
    prog = Progress(len(cids), label="성질 ")
    for i in range(0, len(cids), 200):
        ch = cids[i:i + 200]
        d = get_json(PUG.format("", "property/Title,MolecularFormula,MolecularWeight/JSON").replace("cid//", "cid/"),
                     data={"cid": ",".join(map(str, ch))})
        for p in d.get("PropertyTable", {}).get("Properties", []):
            props[p["CID"]] = p
        prog.step(len(ch))
    prog.finish()

    keep = []
    for c in cids:
        p = props.get(c)
        if not p:
            continue
        f, mw = p.get("MolecularFormula", ""), float(p.get("MolecularWeight") or 0)
        title = p.get("Title") or names.get(c, "")
        if "." in f or not re.search(r"C", f) or not re.search(r"H", f) or not (60 <= mw <= 1500):
            continue
        if not name_ok(title):
            continue
        keep.append((c, title, f, mw))
    print(f"  - 단일 유기 저분자·검색 가능한 이름: {len(keep):,}개")

    syn = {}
    prog = Progress(len(keep), label="동의어 ")
    for i in range(0, len(keep), 100):
        ch = [k[0] for k in keep[i:i + 100]]
        d = get_json(PUG.format("", "synonyms/JSON").replace("cid//", "cid/"), data={"cid": ",".join(map(str, ch))})
        for info in d.get("InformationList", {}).get("Information", []):
            syn[info["CID"]] = info.get("Synonym", [])
        prog.step(len(ch))
    prog.finish()

    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "cas", "cid", "formula", "mw", "synonyms"])
        for c, title, f, mw in keep:
            s = syn.get(c, [])
            cas = next((x for x in s if CAS_RE.match(x)), "")
            w.writerow([title, cas, c, f, round(mw, 2), "|".join(x.replace("|", " ") for x in s[:40])])
    print(f"  - 저장: {OUT}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
