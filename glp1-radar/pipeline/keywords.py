"""키워드 설정(config/keywords.json) 로딩, 로컬 매칭, 소스별 검색식 생성."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

_BOUND = r"[a-z0-9]"


@lru_cache(maxsize=4096)
def compile_term(term: str) -> re.Pattern:
    """단어 경계를 지키는 대소문자 무시 패턴. 끝의 *는 접두어 매칭."""
    t = term.strip().lower()
    prefix = t.endswith("*")
    if prefix:
        t = t[:-1]
    body = r"[\s\-]+".join(re.escape(w) for w in t.split())
    pat = rf"(?<!{_BOUND}){body}"
    if not prefix:
        pat += rf"(?!{_BOUND})"
    return re.compile(pat, re.IGNORECASE)


def find_terms(text: str, terms: list[str]) -> list[str]:
    return [t for t in terms if compile_term(t).search(text)]


def any_term(text: str, terms: list[str]) -> bool:
    return any(compile_term(t).search(text) for t in terms)


@dataclass
class Axis:
    key: str
    name: str
    question: str
    all_of: list[list[str]]
    any_alone: list[str]

    def match(self, text: str) -> list[str]:
        """매칭되면 근거 키워드 목록, 아니면 빈 리스트."""
        hits = find_terms(text, self.any_alone)
        if hits:
            return hits
        if not self.all_of:
            return []
        evidence: list[str] = []
        for group in self.all_of:
            g = find_terms(text, group)
            if not g:
                return []
            evidence.extend(g[:2])
        return evidence


@dataclass
class Keywords:
    raw: dict
    axes: dict[str, Axis] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict) -> "Keywords":
        groups = raw["groups"]
        axes = {}
        for key, a in raw["axes"].items():
            axes[key] = Axis(
                key=key,
                name=a["name"],
                question=a.get("question", ""),
                all_of=[groups[g] for g in a.get("all_of", [])],
                any_alone=a.get("any_alone", []),
            )
        return cls(raw=raw, axes=axes)

    # ---- 로컬 판정 -------------------------------------------------------
    def clean(self, text: str) -> str:
        """매칭 전에 상투 문구(주사 방법 설명 등)를 지운다."""
        for ph in (self.raw.get("ignore_phrases") or {}).get("phrases", []):
            text = compile_term(ph).sub(" ", text)
        return text

    def match_axes(self, text: str) -> dict[str, list[str]]:
        out = {}
        for key, axis in self.axes.items():
            ev = axis.match(text)
            if ev:
                out[key] = ev
        return out

    def is_excluded(self, text: str) -> bool:
        for key in ("exclude", "exclude_topics"):
            ex = self.raw.get(key) or {}
            if ex and any_term(text, ex.get("if_any", [])) and not any_term(text, ex.get("unless_any", [])):
                return True
        return False

    def model_tags(self, text: str) -> list[str]:
        return [k for k, terms in self.raw.get("model_tags", {}).items() if any_term(text, terms)]

    def marker_groups(self, text: str) -> dict[str, list[str]]:
        out = {}
        for g, terms in self.raw.get("marker_groups", {}).items():
            hits = find_terms(text, terms)
            if hits:
                out[g] = hits
        return out

    def mention_count(self, text: str, group: str) -> int:
        return sum(len(compile_term(t).findall(text)) for t in self.raw["groups"].get(group, []))

    def drugs(self, text: str) -> list[str]:
        found = [d for d, terms in self.raw.get("drugs", {}).items() if any_term(text, terms)]
        if not found and any_term(text, self.raw["groups"].get("glp1", [])):
            found = ["GLP-1(일반)"]
        return found

    def design_flags(self, text: str) -> dict:
        """체중 독립 효과 단서, GLP-1 vs 다른 감량 방식 직접 비교 단서 (규칙 기반)."""
        ds = self.raw.get("design_signals", {})
        glp1 = any_term(text, self.raw["groups"].get("glp1", []))
        return {
            "weight_independent": any_term(text, ds.get("weight_independent", [])),
            "head_to_head": glp1 and any_term(text, ds.get("comparator", [])),
        }

    # ---- 검색식 ---------------------------------------------------------
    def pubmed_queries(self) -> dict[str, str]:
        """축별 PubMed 검색식. 한글 키워드는 PubMed에서 의미가 없어 제외."""
        def q(term: str) -> str:
            return '"' + term.replace('"', "") + '"[tiab]'

        def ascii_only(terms):
            return [t for t in terms if t.isascii()]

        out = {}
        for key, axis in self.axes.items():
            parts = []
            if axis.all_of:
                ands = ["(" + " OR ".join(q(t) for t in ascii_only(g)) + ")" for g in axis.all_of]
                parts.append("(" + " AND ".join(ands) + ")")
            alone = ascii_only(axis.any_alone)
            if alone:
                parts.append("(" + " OR ".join(q(t) for t in alone) + ")")
            if parts:
                out[key] = " OR ".join(parts)
        return out
