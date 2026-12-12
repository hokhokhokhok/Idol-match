"""PubMed (NCBI E-utilities) 수집기: 축별 검색식으로 최근 등록분(Entrez date) PMID를 모아 초록 메타데이터를 받는다."""
from __future__ import annotations

import logging
import os
import time
import xml.etree.ElementTree as ET
from datetime import date

from .affil import country, institution
from .http import TIMEOUT, session

log = logging.getLogger(__name__)
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _common_params() -> dict:
    p = {"tool": "glp1-research-radar"}
    if os.environ.get("NCBI_API_KEY"):
        p["api_key"] = os.environ["NCBI_API_KEY"]
    if os.environ.get("NCBI_EMAIL"):
        p["email"] = os.environ["NCBI_EMAIL"]
    return p


def _pause():
    time.sleep(0.12 if os.environ.get("NCBI_API_KEY") else 0.4)


def search(queries: dict[str, str], start: date, end: date, retmax: int = 500) -> list[str]:
    s = session()
    pmids: list[str] = []
    for axis, term in queries.items():
        params = {
            **_common_params(),
            "db": "pubmed",
            "term": term,
            "datetype": "edat",
            "mindate": start.strftime("%Y/%m/%d"),
            "maxdate": end.strftime("%Y/%m/%d"),
            "retmax": retmax,
            "retmode": "json",
        }
        r = s.post(f"{BASE}/esearch.fcgi", data=params, timeout=TIMEOUT)
        r.raise_for_status()
        ids = r.json().get("esearchresult", {}).get("idlist", [])
        log.info("PubMed 축 %s: %d건", axis, len(ids))
        for i in ids:
            if i not in pmids:
                pmids.append(i)
        _pause()
    return pmids


def fetch(pmids: list[str]) -> list[dict]:
    s = session()
    items: list[dict] = []
    for i in range(0, len(pmids), 100):
        batch = pmids[i : i + 100]
        params = {**_common_params(), "db": "pubmed", "id": ",".join(batch), "retmode": "xml", "rettype": "abstract"}
        r = s.post(f"{BASE}/efetch.fcgi", data=params, timeout=TIMEOUT)
        r.raise_for_status()
        items.extend(parse_xml(r.content))
        _pause()
    return items


def _text(el) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def parse_xml(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    out = []
    for art in root.iter("PubmedArticle"):
        mc = art.find("MedlineCitation")
        if mc is None:
            continue
        pmid = _text(mc.find("PMID"))
        a = mc.find("Article")
        if a is None:
            continue
        title = _text(a.find("ArticleTitle"))
        parts = []
        for ab in a.findall("Abstract/AbstractText"):
            label = ab.get("Label")
            t = _text(ab)
            parts.append(f"{label}: {t}" if label else t)
        abstract = "\n".join(p for p in parts if p)
        journal = _text(a.find("Journal/Title")) or _text(a.find("Journal/ISOAbbreviation"))
        pd = a.find("Journal/JournalIssue/PubDate")
        published = " ".join(_text(pd.find(k)) for k in ("Year", "Month", "Day") if pd is not None and pd.find(k) is not None)
        if not published and pd is not None:
            published = _text(pd.find("MedlineDate"))
        authors, affs = [], []
        for au in a.findall("AuthorList/Author"):
            last, fore, ini = _text(au.find("LastName")), _text(au.find("ForeName")), _text(au.find("Initials"))
            # 그룹 트래킹용 이름은 이니셜이 아닌 전체 이름 (Kim J 같은 동명이인 충돌 방지)
            name = f"{last} {fore or ini}".strip() or _text(au.find("CollectiveName"))
            if name:
                authors.append(name)
                affs.append(_text(au.find("AffiliationInfo/Affiliation")))
        affil = next((x for x in affs if x), "")
        # 교신·책임 저자는 보통 마지막 저자
        last_aff = next((x for x in reversed(affs) if x), "")
        insts = []
        for x in [last_aff, affil] + affs:
            inst = institution(x)
            if inst and inst not in insts:
                insts.append(inst)
        pub_types = [_text(p) for p in a.findall("PublicationTypeList/PublicationType")]
        doi = ""
        for aid in art.findall("PubmedData/ArticleIdList/ArticleId"):
            if aid.get("IdType") == "doi":
                doi = _text(aid).lower()
        if not doi:
            for eid in a.findall("ELocationID"):
                if eid.get("EIdType") == "doi":
                    doi = _text(eid).lower()
        keywords = [_text(k) for k in mc.findall("KeywordList/Keyword")]
        mesh = [_text(m.find("DescriptorName")) for m in mc.findall("MeshHeadingList/MeshHeading")]

        lowered = {p.lower() for p in pub_types}
        if lowered & {"published erratum", "retraction of publication", "expression of concern"}:
            continue  # 정정·철회 공지는 수집하지 않음
        if lowered & {"comment", "letter", "editorial"}:
            evidence = "commentary"
        elif "preprint" in lowered:
            evidence = "preprint"
        elif lowered & {"review", "systematic review", "meta-analysis"}:
            evidence = "review"
        elif "congress" in lowered:
            evidence = "conference_abstract"
        else:
            evidence = "peer_reviewed"

        out.append(
            {
                "id": f"pmid:{pmid}",
                "source": "pubmed",
                "type": "paper",
                "evidence": evidence,
                "title": title,
                "abstract": abstract,
                "match_text": " ".join([title, abstract, " ".join(keywords), " ".join(mesh)]),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                "doi": doi,
                "pmid": pmid,
                "journal": journal,
                "published": published,
                "authors": authors[:5] + (authors[-1:] if len(authors) > 5 else []),
                "author_count": len(authors),
                "last_author": authors[-1] if len(authors) > 1 else (authors[0] if authors else ""),
                "affiliation": affil[:200],
                "last_affiliation": last_aff[:200],
                "institutions": insts[:4],
                "country": country(last_aff) or country(affil),
                "pub_types": pub_types,
            }
        )
    return out


def collect(kw, start: date, end: date) -> list[dict]:
    pmids = search(kw.pubmed_queries(), start, end)
    log.info("PubMed 합계 PMID %d건", len(pmids))
    return fetch(pmids) if pmids else []
