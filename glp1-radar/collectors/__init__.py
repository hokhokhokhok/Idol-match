"""소스별 수집기. 각 모듈의 collect(kw, start, end)는 공통 스키마 dict 리스트를 돌려준다.

공통 필드: id, source, type(paper|preprint|trial), evidence, title, abstract(저장 안 함),
match_text(저장 안 함), url, doi, journal, published, authors, affiliation
"""
from . import biorxiv, ctgov, pubmed

COLLECTORS = {
    "pubmed": pubmed.collect,
    "biorxiv": biorxiv.collect,
    "ctgov": ctgov.collect,
}
