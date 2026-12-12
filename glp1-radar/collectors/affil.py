"""소속(affiliation) 문자열에서 기관명·국가를 뽑는다. 연구 그룹 트래킹용 규칙 기반 정규화."""
from __future__ import annotations

import re

_INST_WORDS = re.compile(
    r"univers|hospital|hôpital|ospedale|klinikum|institut|college|school of medicine|medical center|medical centre|clinic|"
    r"laborator|research center|research centre|academy|foundation|\binc\b|\bltd\b|\bllc\b|gmbh|"
    r"co\.,|corporation|l'or[ée]al|galderma|amorepacific|unilever|beiersdorf|shiseido|nestl|대학|병원",
    re.I,
)
_PREFER = re.compile(r"univers|hospital|hôpital|hospital|ospedale|klinikum|policlinico|institut|medical cent|대학|병원|\binc\b|\bltd\b|l'or[ée]al|galderma|amorepacific|shiseido|beiersdorf", re.I)
_EMAIL = re.compile(r"\S+@\S+")

_COUNTRY_ALIASES = {
    "usa": "USA", "u.s.a": "USA", "united states": "USA", "united states of america": "USA", "us": "USA",
    "uk": "UK", "united kingdom": "UK", "england": "UK", "scotland": "UK", "wales": "UK",
    "republic of korea": "Korea", "south korea": "Korea", "korea": "Korea", "kor": "Korea",
    "people's republic of china": "China", "p.r. china": "China", "pr china": "China", "china": "China", "chn": "China",
    "japan": "Japan", "jpn": "Japan", "germany": "Germany", "deu": "Germany", "france": "France", "fra": "France",
    "italy": "Italy", "ita": "Italy", "spain": "Spain", "esp": "Spain", "brazil": "Brazil", "bra": "Brazil",
    "canada": "Canada", "can": "Canada", "australia": "Australia", "aus": "Australia", "india": "India", "ind": "India",
    "taiwan": "Taiwan", "twn": "Taiwan", "türkiye": "Türkiye", "turkey": "Türkiye", "tur": "Türkiye",
    "netherlands": "Netherlands", "the netherlands": "Netherlands", "switzerland": "Switzerland", "sweden": "Sweden",
    "denmark": "Denmark", "belgium": "Belgium", "israel": "Israel", "iran": "Iran", "saudi arabia": "Saudi Arabia",
    "egypt": "Egypt", "mexico": "Mexico", "poland": "Poland", "singapore": "Singapore", "austria": "Austria",
    "greece": "Greece", "portugal": "Portugal", "ireland": "Ireland", "finland": "Finland", "norway": "Norway",
    "thailand": "Thailand", "pakistan": "Pakistan", "lebanon": "Lebanon", "lbn": "Lebanon", "grenada": "Grenada", "grd": "Grenada",
}
_US_STATES = {"al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in", "ia", "ks", "ky", "la", "me",
              "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa",
              "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy", "new york", "california", "texas",
              "massachusetts", "pennsylvania", "ohio", "michigan", "illinois", "florida", "north carolina", "maryland"}


def _segments(aff: str) -> list[str]:
    aff = _EMAIL.sub("", aff or "")
    return [s.strip(" .;") for s in re.split(r"[,;]", aff) if s.strip(" .;")]


def institution(aff: str) -> str:
    segs = _segments(aff)
    pref = [s for s in segs if _PREFER.search(s)]
    if pref:
        return pref[0][:80]
    any_ = [s for s in segs if _INST_WORDS.search(s)]
    if any_:
        return any_[0][:80]
    # 기관 단어가 없으면 부서·단위가 아닌 첫 구간 (예: "Plastic Surgery Unit, Villa dei Fiori, ...")
    rest = [s for s in segs if not re.search(r"department|departamento|département|dipartimento|abteilung|division|unit\b|section|faculty|program|\bdept|service|servicio|\d{4,}", s, re.I)]
    return rest[0][:80] if rest else ""


def country(aff: str) -> str:
    segs = _segments(aff)
    for s in reversed(segs[-3:]):
        k = re.sub(r"[^a-z' .]", "", s.lower()).strip(" .")
        k2 = re.sub(r"\s+\d.*$", "", k)
        for cand in (k, k2, k.split()[-1] if k else ""):
            if cand in _COUNTRY_ALIASES:
                return _COUNTRY_ALIASES[cand]
        if k in _US_STATES or k2 in _US_STATES:
            return "USA"
    return ""
