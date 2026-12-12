"""bioRxiv / medRxiv 수집기.

api.biorxiv.org는 키워드 검색이 없어서 기간 내 전체 프리프린트 목록(페이지당 100건)을 받아
로컬 축 필터로 거른다.
"""
from __future__ import annotations

import logging
import time
from datetime import date

from .affil import country
from .http import TIMEOUT, session

log = logging.getLogger(__name__)
BASE = "https://api.biorxiv.org/details"


def fetch_server(server: str, start: date, end: date, max_pages: int = 60) -> list[dict]:
    s = session()
    cursor, total, pages = 0, None, 0
    rows: list[dict] = []
    while pages < max_pages:
        url = f"{BASE}/{server}/{start.isoformat()}/{end.isoformat()}/{cursor}/json"
        r = s.get(url, timeout=90)  # api.biorxiv.org는 응답이 느릴 때가 많다
        r.raise_for_status()
        data = r.json()
        coll = data.get("collection") or []
        msg = (data.get("messages") or [{}])[0]
        if total is None:
            try:
                total = int(msg.get("total", 0))
            except (TypeError, ValueError):
                total = 0
        rows.extend(coll)
        pages += 1
        cursor += len(coll)
        if not coll or cursor >= (total or 0):
            break
        time.sleep(0.3)
    if total and cursor < total:
        log.warning("%s: %d/%d건만 받음 (max_pages 제한)", server, cursor, total)
    log.info("%s 원본 %d건", server, len(rows))
    return rows


def normalize(row: dict, server: str) -> dict:
    doi = (row.get("doi") or "").lower()
    version = row.get("version") or "1"
    published_doi = row.get("published") or ""
    if published_doi.upper() == "NA":
        published_doi = ""
    authors = [a.strip() for a in (row.get("authors") or "").split(";") if a.strip()]
    title = (row.get("title") or "").strip()
    abstract = (row.get("abstract") or "").strip()
    return {
        "id": f"doi:{doi}",
        "source": server,
        "type": "preprint",
        "evidence": "preprint",
        "title": title,
        "abstract": abstract,
        "match_text": f"{title} {abstract}",
        "url": f"https://www.{server}.org/content/{doi}v{version}",
        "doi": doi,
        "published_doi": published_doi.lower(),
        "journal": f"{server} ({row.get('category', '')})",
        "published": row.get("date", ""),
        "authors": authors[:5] + (authors[-1:] if len(authors) > 5 else []),
        "author_count": len(authors),
        "last_author": row.get("author_corresponding") or (authors[-1] if authors else ""),
        "affiliation": (row.get("author_corresponding_institution") or "")[:200],
        "institutions": [(row.get("author_corresponding_institution") or "")[:80]] if row.get("author_corresponding_institution") else [],
        "country": country(row.get("author_corresponding_institution") or ""),
        "version": version,
    }


def _ver(row: dict) -> int:
    try:
        return int(row.get("version") or 1)
    except (TypeError, ValueError):
        return 1


def collect(kw, start: date, end: date) -> list[dict]:
    cfg = kw.raw.get("biorxiv", {})
    out: list[dict] = []
    for server in cfg.get("servers", ["biorxiv", "medrxiv"]):
        try:
            rows = fetch_server(server, start, end, cfg.get("max_pages_per_server", 60))
        except Exception as e:  # 한 서버 실패가 전체를 막지 않게
            log.error("%s 수집 실패: %s", server, e)
            continue
        # 같은 DOI의 여러 버전 중 최신만
        latest: dict[str, dict] = {}
        for row in rows:
            d = (row.get("doi") or "").lower()
            if d and (d not in latest or _ver(row) > _ver(latest[d])):
                latest[d] = row
        out.extend(normalize(r, server) for r in latest.values())
    return out
