"""2단계: PubMed 근거 수집 (NCBI E-utilities, Biopython Entrez).

성분 × 효능 조합마다
  (성분명[tiab] OR 동의어[tiab] ...) AND (효능 core 키워드 OR ...) AND (피부 필터)
로 ESearch(count + PMID 최대 200개, usehistory=y) → 새 PMID만 EFetch(XML)로 저장.

- 속도: API 키 있으면 초당 10회, 없으면 3회. 실패 시 지수 백오프 재시도.
- 체크포인트: 조합마다 바로 커밋. 같은 검색식으로 이미 수집한 조합은 건너뜀.
  (keywords.json이나 동의어가 바뀌어 검색식이 달라진 조합만 다시 수집)
- 최적화: 성분명 AND 피부필터 결과가 0건이면 효능별 검색을 생략하고 0건으로 기록.
"""
from __future__ import annotations

import datetime as dt
import http.client
import re
import socket
import sys
import xml.etree.ElementTree as ET
from urllib.error import HTTPError, URLError

from Bio import Entrez

from common import (DATA, PILOT_EFFECTS, Progress, RateLimiter, connect, fmt_duration, is_pilot,
                    load_config, load_focus, load_keywords, ncbi_rate, pilot_ingredient_ids, with_backoff)

RETMAX = 200
LIBRARY_EFFECTS = ("미백", "항노화")
MAX_NAMES = 11  # INCI + 동의어 10
SKIN_FILTER = ('(skin OR keratinocyte* OR fibroblast* OR epidermis OR dermis OR cosmetic* '
               'OR topical OR scalp OR "hair follicle")')
# 중점 축(오토파지·멜라노파지)은 멜라노사이트·B16 세포 연구가 핵심이라 필터를 넓힌다
FOCUS_FILTER = ('(skin OR keratinocyte* OR fibroblast* OR epidermis OR dermis OR cosmetic* '
                'OR topical OR scalp OR "hair follicle" OR melanocyte* OR B16* OR "MNT-1" OR sebocyte*) '
                'NOT (retina* OR "retinal pigment epithelium" OR macular)')
THIS_YEAR = dt.date.today().year
RECENT_FROM = THIS_YEAR - 4  # 최근 5년 = 올해 포함 5개 연도
ERROR_LOG = DATA / "fetch_errors.log"

RETRYABLE = (HTTPError, URLError, http.client.HTTPException, socket.timeout, TimeoutError,
             ConnectionError, ET.ParseError, OSError, RuntimeError)


def _giveup(e) -> bool:
    return isinstance(e, RuntimeError) or (isinstance(e, HTTPError) and e.code in (400, 404, 414))


# ---------------------------------------------------------------- 검색식
def _clean_name(n: str) -> str:
    n = re.sub(r"\([^)]*\)", " ", n)
    n = re.sub(r'["\[\]{}*]', " ", n)
    return " ".join(n.split())


def _kw(term: str) -> str:
    term = term.replace('"', "").strip()
    return f'"{term}"' if re.search(r"[\s\-/+]", term) else term


def ingredient_block(names: list[str]) -> str | None:
    seen, terms = set(), []
    for n in names:
        c = _clean_name(n)
        if len(c) < 3 or c.lower() in seen:
            continue
        seen.add(c.lower())
        terms.append(f'"{c}"[tiab]')
        if len(terms) >= MAX_NAMES:
            break
    return "(" + " OR ".join(terms) + ")" if terms else None


def effect_block(core: list[str]) -> str:
    return "(" + " OR ".join(_kw(k) for k in core) + ")"


def effect_query(spec: dict) -> str:
    return spec.get("query") or effect_block(spec["core"])


# ---------------------------------------------------------------- E-utilities
class PubMed:
    def __init__(self, cfg):
        Entrez.email = cfg["ncbi_email"]
        Entrez.tool = "cosmetic_efficacy_db"
        if cfg["ncbi_api_key"]:
            Entrez.api_key = cfg["ncbi_api_key"]
        Entrez.max_tries = 1  # 재시도는 with_backoff에서 처리
        self.limiter = RateLimiter(ncbi_rate(cfg))
        self.calls = 0

    def _call(self, fn, what):
        def run():
            self.limiter.wait()
            self.calls += 1
            h = fn()
            try:
                data = h.read()
            finally:
                h.close()
            return ET.fromstring(data)

        return with_backoff(run, what=what, retry_on=RETRYABLE, giveup=_giveup)

    def esearch(self, term: str, retmax: int = RETMAX) -> tuple[int, list[str]]:
        root = self._call(lambda: Entrez.esearch(db="pubmed", term=term, retmax=retmax,
                                                 usehistory="y", sort="relevance"), "ESearch")
        err = root.find("ERROR")
        if err is not None and root.find("Count") is None:
            raise RuntimeError(f"ESearch 오류: {err.text}")
        count = int(root.findtext("Count") or 0)
        ids = [e.text for e in root.findall("IdList/Id") if e.text]
        return count, ids

    def efetch(self, pmids: list[str]) -> list[dict]:
        root = self._call(lambda: Entrez.efetch(db="pubmed", id=",".join(pmids), retmode="xml"), "EFetch")
        out = []
        for art in list(root):
            p = parse_article(art)
            if p:
                out.append(p)
        return out


def _text(el) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def parse_article(art) -> dict | None:
    pmid = art.findtext(".//PMID")
    if not pmid:
        return None
    title = _text(art.find(".//ArticleTitle")) or _text(art.find(".//BookTitle"))
    parts = []
    for a in art.findall(".//Abstract/AbstractText"):
        label = a.get("Label")
        t = _text(a)
        parts.append(f"{label}: {t}" if label else t)
    year = None
    for path in (".//Article/Journal/JournalIssue/PubDate/Year", ".//PubDate/Year",
                 ".//Article/ArticleDate/Year", ".//PubMedPubDate[@PubStatus='pubmed']/Year"):
        y = art.findtext(path)
        if y and y.strip().isdigit():
            year = int(y)
            break
    if year is None:
        md = art.findtext(".//PubDate/MedlineDate") or ""
        m = re.search(r"(19|20)\d{2}", md)
        year = int(m.group(0)) if m else None
    pub_types = [_text(e) for e in art.findall(".//PublicationTypeList/PublicationType")]
    mesh = [_text(e) for e in art.findall(".//MeshHeadingList/MeshHeading/DescriptorName")]
    chems = [(_text(c.find("NameOfSubstance")), (c.findtext("RegistryNumber") or "").strip())
             for c in art.findall(".//ChemicalList/Chemical")]
    return {"chems": chems, "pmid": pmid, "year": year, "pub_types": "|".join(pub_types), "mesh": "|".join(mesh),
            "title": title, "abstract": " ".join(parts)}


# ---------------------------------------------------------------- 수집 루프
def log_error(msg: str):
    with open(ERROR_LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}\t{msg}\n")


def store_papers(con, pm: PubMed, pmids: list[str]):
    if not pmids:
        return
    have = set()
    for i in range(0, len(pmids), 500):
        chunk = pmids[i:i + 500]
        q = "SELECT pmid FROM papers WHERE pmid IN (%s)" % ",".join("?" * len(chunk))
        have.update(r[0] for r in con.execute(q, chunk))
    missing = [p for p in pmids if p not in have]
    for i in range(0, len(missing), 200):
        batch = missing[i:i + 200]
        got = pm.efetch(batch)
        con.executemany(
            "INSERT OR IGNORE INTO papers VALUES (:pmid,:year,:pub_types,:mesh,:title,:abstract)", got)
        returned = {g["pmid"] for g in got}
        # 응답에 없던 PMID는 빈 행으로 막아 무한 재요청을 방지
        con.executemany("INSERT OR IGNORE INTO papers (pmid) VALUES (?)",
                        [(p,) for p in batch if p not in returned])


def main():
    print("[2단계] PubMed 근거 수집")
    cfg = load_config()
    kw = load_keywords()
    focus = load_focus()
    effects = list(kw)
    if "--focus-only" in sys.argv:
        effects = []
    if "--no-focus" not in sys.argv:
        effects += list(focus)
    kw.update(focus)
    con = connect()

    ids = None
    if is_pilot():
        effects = [e for e in PILOT_EFFECTS if e in kw] + list(focus)
        ids = set(pilot_ingredient_ids(con))
    rows = con.execute("SELECT id, inci, origin FROM ingredients WHERE excluded=0 "
                       "ORDER BY is_notified DESC, priority DESC, id").fetchall()
    if ids is not None:
        rows = [r for r in rows if r["id"] in ids]
    syn = {}
    for r in con.execute("SELECT ingredient_id, synonym FROM synonyms ORDER BY rowid"):
        syn.setdefault(r[0], []).append(r[1])
    existing = {(r[0], r[1]): r[2] for r in con.execute("SELECT ingredient_id, effect, query FROM hits")}

    # 할 일 계산
    plan = []
    ndone = 0
    for r in rows:
        block = ingredient_block([r["inci"]] + syn.get(r["id"], []))
        if not block:
            continue
        todo = []
        # 라이브러리 성분(2,600여 종)은 시간 절약을 위해 중점 축 + 미백·항노화만 (--full-library 면 전부)
        effs = effects if r["origin"] != "library" or "--full-library" in sys.argv else \
            [e for e in effects if e in focus or e in LIBRARY_EFFECTS]
        for e in effs:
            flt = FOCUS_FILTER if e in focus else SKIN_FILTER
            q = f"{block} AND {effect_query(kw[e])} AND {flt}"
            if existing.get((r["id"], e)) != q:
                todo.append((e, q))
            else:
                ndone += 1
        plan.append((r, block, todo))

    total = sum(len(t) for _, _, t in plan) + ndone
    remaining = sum(len(t) for _, _, t in plan)
    done = total - remaining
    rate = ncbi_rate(cfg)
    print(f"  - 성분 {len(plan):,}개 × 효능 최대 {len(effects)}개 = {total:,}조합 (이미 수집 {done:,}, 남음 {remaining:,})")
    print(f"  - 요청 속도: 초당 {rate:.0f}회 ({'API 키 사용' if cfg['ncbi_api_key'] else 'API 키 없음'})")
    if remaining == 0:
        print("  - 새로 수집할 조합이 없습니다.")
        return
    # 대략적 예상: 조합당 ESearch 1회 + EFetch 평균 0.6회, 0건 성분은 1회로 끝
    est = remaining * 1.6 / rate
    print(f"  - 예상 소요: 최대 약 {fmt_duration(est)} (0건 성분이 많으면 더 짧아짐). 중간에 꺼도 이어서 수집됩니다.")

    pm = PubMed(cfg)
    prog = Progress(total, done, label="PubMed ")
    errors = 0
    try:
        for r, block, todo in plan:
            if not todo:
                continue
            iid, name = r["id"], r["inci"]
            now = dt.datetime.now().isoformat(timespec="seconds")
            try:
                flt = FOCUS_FILTER if any(e in focus for e, _ in todo) else SKIN_FILTER
                probe, _ = pm.esearch(f"{block} AND {flt}", retmax=0)
            except Exception as e:
                errors += 1
                log_error(f"probe\t{name}\t{e}")
                prog.step(len(todo), note=f"{name} (오류, 다음에 재시도)")
                continue
            if probe == 0:
                con.executemany(
                    "INSERT OR REPLACE INTO hits VALUES (?,?,0,0,'',?,?)",
                    [(iid, e, q, now) for e, q in todo])
                con.commit()
                prog.step(len(todo), note=f"{name} (0건)")
                continue
            for e, q in todo:
                try:
                    count, pmids = pm.esearch(q)
                    recent = None
                    if count > RETMAX:
                        recent, _ = pm.esearch(f"({q}) AND ({RECENT_FROM}:{THIS_YEAR}[dp])", retmax=0)
                    store_papers(con, pm, pmids)
                    con.execute("INSERT OR REPLACE INTO hits VALUES (?,?,?,?,?,?,?)",
                                (iid, e, count, recent, ",".join(pmids), q, now))
                    con.commit()
                    prog.step(note=f"{name}·{e} {count}건")
                except Exception as ex:
                    con.rollback()
                    errors += 1
                    log_error(f"{e}\t{name}\t{ex}")
                    prog.step(note=f"{name}·{e} 오류")
    except KeyboardInterrupt:
        con.commit()
        prog.finish()
        print("  중단됨. 다시 실행하면 이어서 수집합니다.")
        raise
    prog.finish()
    n_papers = con.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
    print(f"  - 완료: 요청 {pm.calls:,}회, 저장된 논문 {n_papers:,}편" + (f", 오류 {errors}건(data/fetch_errors.log, 다시 실행하면 재시도)" if errors else ""))
    con.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
