"""DOI/PMID/NCT 기준 중복 제거 + 최근 아카이브에 이미 나온 항목 제거."""
from __future__ import annotations

import re

_SOURCE_RANK = {"pubmed": 0, "clinicaltrials": 1, "biorxiv": 2, "medrxiv": 2}


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (t or "").lower())[:180]


def keys(item: dict) -> list[str]:
    ks = [item["id"]]
    if item.get("doi"):
        ks.append("doi:" + item["doi"].lower())
    if item.get("published_doi"):
        ks.append("doi:" + item["published_doi"].lower())
    if item.get("pmid"):
        ks.append("pmid:" + item["pmid"])
    nt = norm_title(item.get("title", ""))
    if len(nt) > 30:
        ks.append("title:" + nt)
    return ks


def dedupe(items: list[dict], seen: set[str] | None = None) -> tuple[list[dict], int]:
    """중복을 지우고 (남은 항목, 과거 아카이브와 겹쳐 지운 수)를 돌려준다.
    같은 논문이 PubMed와 프리프린트에 모두 있으면 PubMed(피어리뷰)를 남긴다."""
    seen = seen or set()
    ordered = sorted(items, key=lambda x: _SOURCE_RANK.get(x.get("source", ""), 9))
    taken: set[str] = set()
    out: list[dict] = []
    dropped_seen = 0
    for it in ordered:
        ks = keys(it)
        if any(k in taken for k in ks):
            continue
        taken.update(ks)
        if any(k in seen for k in ks):
            dropped_seen += 1
            continue
        out.append(it)
    return out, dropped_seen
