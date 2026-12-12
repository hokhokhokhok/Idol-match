"""5단계(중점 탐색): 오토파지·선택적 오토파지·멜라노파지 문헌에서 '아직 DB에 없는' 후보 물질 찾기.

성분명 없이 축별 PubMed 식 AND 피부·멜라노사이트 필터로 논문을 최대 MAX_PER_AXIS편 모은 뒤,
각 논문의 MeSH 화학물질 목록(ChemicalList)을 세어 자주 등장하는 물질을 뽑는다.
- 단백질·효소·일반 분류(RegistryNumber '0', 'EC ...')는 제외
- DB에 있는 성분(CAS·이름 일치)은 '등재', 없으면 '신규 후보'로 표시
결과: DB focus_lit / focus_chem 테이블, data/focus_candidates.csv
체크포인트: 같은 검색식으로 이미 받은 축은 건너뜀.
"""
from __future__ import annotations

import csv
import datetime as dt
import importlib
import json
import re
import sys

from common import DATA, Progress, connect, load_config, load_focus, norm_inci

fetch = importlib.import_module("02_fetch_pubmed")

MAX_PER_AXIS = 4000
DDL = """
CREATE TABLE IF NOT EXISTS focus_query (axis TEXT PRIMARY KEY, query TEXT, count INTEGER, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS focus_lit (axis TEXT, pmid TEXT, PRIMARY KEY (axis, pmid));
CREATE TABLE IF NOT EXISTS focus_chem (pmid TEXT, name TEXT, regno TEXT, PRIMARY KEY (pmid, name));
"""

# 물질이 아니라 표지자·도구·일반 분류인 것
NOT_CANDIDATE = re.compile(
    r"protein|proteins|kinase|receptor|antibod|antigen|RNA|DNA|enzyme|peptide fragment|"
    r"^melanins?$|monophenol|tyrosinase|sirolimus|bafilomycin|chloroquine|3-methyladenine|"
    r"hydroxychloroquine|culture media|reactive oxygen|^oxygen$|^water$|^glucose$|"
    r"^sodium chloride$|dimethyl sulfoxide|^ethanol$|^solvents?$|^plant extracts?$|"
    r"^biomarkers?$|^ligands?$|^lipids?$|^cytokines?$|^interleukin|interferon|tumor necrosis|"
    r"^hydrogen peroxide$|^nitric oxide$|^calcium$|^iron$|^zinc$|^ubiquitin|^adenosine triphosphate$|"
    r"^NAD$|^antineoplastic|^antioxidants?$|^anti-inflammatory|^drugs, chinese|^phytochemicals$|"
    r"^flavonoids$|^polyphenols$|^lysosomal|^microRNAs?$|^transcription factor|^anthocyanins$|"
    r"^dermatologic agents$|^skin lightening|^cosmetics$|^sunscreening|^tamoxifen$|^doxorubicin$|"
    r"cisplatin|paclitaxel|^ultraviolet|^lipopolysaccharides$|^cholesterol$|^fatty acids$|"
    # 실험 모델 유도제·항암제·호르몬·생체 고분자 등 화장품 소재로 보기 어려운 것
    r"growth factor|^adenine$|^collagen$|^keratins$|^glycogen$|^ferritins$|^rhodopsin$|bleomycin|bortezomib|"
    r"etoposide|imiquimod|angiotensin|alpha-MSH|melanocyte-stimulating|cyclic AMP|forskolin|"
    r"1-methyl-3-isobutylxanthine|leucyl-leucyl|MG-132|^dopamine$|sodium iodate|titanium|^copper$|"
    r"^carotenoids$|^vitamin a$|insulin|dexamethasone|cyclosporin|methotrexate|^temozolomide|"
    r"vemurafenib|dabrafenib|trametinib|^sorafenib|^gefitinib|^erlotinib|^cycloheximide|^staurosporine|"
    r"^streptozocin|^tunicamycin|^thapsigargin|carbonyl cyanide|^rotenone|^oligomycin|^antimycin|"
    r"^paraquat|^cadmium|^arsenic|^lead$|^nickel|^silicon dioxide|nanoparticle|^polyethylene|^glycols$|"
    r"^histamine$|^estradiol$|^testosterone|^dihydrotestosterone|^hydrocortisone|^prednisolone|"
    r"^tacrolimus|^imatinib|^fluorouracil|^vincristine|^lithium|^wortmannin|^torin|^everolimus|"
    r"^temsirolimus|^rapamycin|^ammonium chloride|^leupeptin|^pepstatin|^E-64|^MG132|^trypan|"
    r"^okadaic|^benzo\(a\)pyrene|^arsenite|^paraformaldehyde|^ethidium|^propidium|"
    r"polyglutamine|cytochrome|calnexin|dextran sulfate|transcription factor|morpholinyl|aminoimidazole|"
    r"AICA ribonucleotide|^superoxides$|phosphoserine|^perylene$|opiomelanocortin|inhibitor alpha|becaplermin|"
    r"dacarbazine|camptothecin|vorinostat|monensin|guanosine|deoxycytidine|benzanthracene|^tritium$|"
    r"polyubiquitin|ovalbumin|malondialdehyde|sodium arsenite|^PP242$|deoxyglucose|^SB \d|carbon tetrachloride|"
    r"^toluene$|pifithrin|deferoxamine|thiazolyl blue|thioredoxin|^nitrogen$|metallothionein|brefeldin|freund|"
    r"dinitrofluorobenzene|dactinomycin|dorsomorphin|vinblastine|docetaxel|remdesivir|nigericin|serum albumin|"
    r"involucrin|ceramide$|calcitonin gene|corticotropin|aquaporin|^iridium$|^bismuth$|^chromium$|amiodarone|"
    r"verapamil|valproic|clarithromycin|azithromycin|doxycycline|ivermectin|neratinib|salinomycin|"
    r"dibutyl phthalate|^phenol$|^gold$|^silver$|^selenium$|calcitriol|^alanine$|^glutamine$|"
    r"adenosine (mono|di|tri)phosphate|methyladenosine|sphingosine$|mevalonic|^dinoprostone|^serotonin|"
    r"^isoproterenol|^phenylethyl alcohol|^galactose$|^sucrose$|aminolevulinic|^eumelanin|dihydroxyphenylalanine|"
    r"^uric acid|^hydrogen sulfide|phenylbutyric|^fenofibrate|^pirfenidone|^aspirin$|^metformin$", re.I)


def main():
    print("[5단계] 중점 탐색: 오토파지 문헌에서 후보 물질 찾기")
    cfg = load_config(ask=False)
    focus = load_focus()
    if not focus:
        print("  - data/focus_autophagy.json 이 없어 건너뜁니다.")
        return
    con = connect()
    con.executescript(DDL)
    pm = fetch.PubMed(cfg)
    done = {r[0]: r[1] for r in con.execute("SELECT axis, query FROM focus_query")}
    for axis, spec in focus.items():
        q = f"{fetch.effect_query(spec)} AND {fetch.FOCUS_FILTER}"
        if done.get(axis) == q:
            print(f"  - {axis}: 이미 수집됨")
            continue
        count, ids = pm.esearch(q, retmax=MAX_PER_AXIS)
        print(f"  - {axis}: PubMed {count:,}편 중 관련도 상위 {len(ids):,}편 화학물질 목록 수집")
        have = {r[0] for r in con.execute("SELECT DISTINCT pmid FROM focus_chem")}
        have |= {r[0] for r in con.execute("SELECT pmid FROM focus_lit")}
        need = [p for p in ids if p not in have]
        prog = Progress(len(need), label=f"{axis} ")
        for i in range(0, len(need), 200):
            batch = need[i:i + 200]
            try:
                got = pm.efetch(batch)
            except Exception as e:  # noqa: BLE001
                fetch.log_error(f"focus\t{axis}\t{e}")
                prog.step(len(batch), note="오류(다시 실행하면 재시도)")
                continue
            con.executemany(
                "INSERT OR IGNORE INTO papers VALUES (:pmid,:year,:pub_types,:mesh,:title,:abstract)", got)
            con.executemany("INSERT OR IGNORE INTO focus_chem VALUES (?,?,?)",
                            [(g["pmid"], n, r) for g in got for n, r in g["chems"] if n])
            con.commit()
            prog.step(len(batch))
        prog.finish()
        con.execute("DELETE FROM focus_lit WHERE axis=?", (axis,))
        con.executemany("INSERT OR IGNORE INTO focus_lit VALUES (?,?)", [(axis, p) for p in ids])
        con.execute("INSERT OR REPLACE INTO focus_query VALUES (?,?,?,?)",
                    (axis, q, count, dt.datetime.now().isoformat(timespec="seconds")))
        con.commit()

    # 집계
    by_cas, by_name = {}, {}
    for r in con.execute("SELECT id, inci, name_ko, cas FROM ingredients WHERE excluded=0"):
        for c in re.split(r"[,/; ]+", r["cas"] or ""):
            if c:
                by_cas[c] = r
        by_name[norm_inci(r["inci"])] = r
    for r in con.execute("SELECT ingredient_id, synonym FROM synonyms"):
        by_name.setdefault(norm_inci(r[1]), {"id": r[0]})
    ing_names = {r[0]: (r[1], r[2]) for r in con.execute("SELECT id, inci, name_ko FROM ingredients")}

    agg = {}
    for axis, pmid, name, regno, year in con.execute(
            "SELECT l.axis, l.pmid, c.name, c.regno, p.year FROM focus_lit l "
            "JOIN focus_chem c ON c.pmid=l.pmid LEFT JOIN papers p ON p.pmid=l.pmid"):
        if not regno or regno == "0" or regno.startswith("EC ") or NOT_CANDIDATE.search(name):
            continue
        a = agg.setdefault(name, {"name": name, "regno": regno, "axes": {}, "pmids": set(), "years": []})
        a["axes"][axis] = a["axes"].get(axis, 0) + 1
        a.setdefault("titled", set())
        if pmid not in a["pmids"]:
            a["pmids"].add(pmid)
            if year:
                a["years"].append(year)
    titles = {}
    allp = list({p for a in agg.values() for p in a["pmids"]})
    for i in range(0, len(allp), 900):
        ch = allp[i:i + 900]
        for r in con.execute("SELECT pmid, title FROM papers WHERE pmid IN (%s)" % ",".join("?" * len(ch)), ch):
            titles[r[0]] = (r[1] or "").lower()
    rows = []
    for a in agg.values():
        key = re.sub(r"\s*\(.*?\)", "", a["name"]).lower()[:18]
        a["titled"] = sum(1 for p in a["pmids"] if key and key in titles.get(p, ""))
        n = len(a["pmids"])
        if n < 2:
            continue
        hit = by_cas.get(a["regno"]) or by_name.get(norm_inci(a["name"]))
        iid = hit["id"] if hit else None
        rows.append({"name": a["name"], "regno": a["regno"], "n": n,
                     "axes": a["axes"], "title_n": a["titled"], "recent": sum(1 for y in a["years"] if y >= dt.date.today().year - 4),
                     "ingredient_id": iid, "db_name": ing_names.get(iid, ("", ""))[1] if iid else "",
                     "pmids": sorted(a["pmids"], key=lambda p: -int(p))[:8]})
    rows.sort(key=lambda r: (-r["title_n"], -r["n"]))
    con.execute("CREATE TABLE IF NOT EXISTS focus_candidates (data TEXT)")
    con.execute("DELETE FROM focus_candidates")
    con.execute("INSERT INTO focus_candidates VALUES (?)", (json.dumps(rows, ensure_ascii=False),))
    con.commit()
    with open(DATA / "focus_candidates.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["물질", "CAS/UNII", "논문 수", "제목 언급", "최근 5년", *focus, "DB 등재", "DB 성분명", "PMID"])
        for r in rows:
            w.writerow([r["name"], r["regno"], r["n"], r["title_n"], r["recent"], *[r["axes"].get(a, 0) for a in focus],
                        "Y" if r["ingredient_id"] else "", r["db_name"], " ".join(r["pmids"])])
    new = [r for r in rows if not r["ingredient_id"]]
    print(f"  - 후보 물질 {len(rows):,}개 (DB 미등재 {len(new):,}) → data/focus_candidates.csv")
    for r in new[:int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 25]:
        print(f"    {r['n']:4d}편 제목{r['title_n']:3d}  {r['name']} ({r['regno']})  {r['axes']}")
    con.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
