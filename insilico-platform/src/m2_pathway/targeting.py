"""타겟 우선순위 스코어 (기획안 4.2).

구조 가용성에 가장 큰 비중(0.25)을 둔다. 도킹할 구조가 없으면 아무리 중요한 타겟이어도
이 플랫폼에서는 다음 단계로 못 가기 때문이다. 구조 없는 고순위 타겟은 별도 목록으로 뺀다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

DEFAULT_WEIGHTS = {
    "centrality": 0.20,      # 경로 내 betweenness
    "literature": 0.20,      # 표현형 연관 근거 문헌 수 (리뷰 제외)
    "disease_assoc": 0.20,   # Open Targets association score
    "structure": 0.25,       # PDB 해상도·공결정 리간드 유무
    "applicability": 0.15,   # 국소 적용 가능성 등 수동 입력
}


@dataclass
class Candidate:
    gene: str
    uniprot: str = ""
    centrality: float = 0.0        # 0~1 정규화된 betweenness
    literature_count: int = 0
    disease_assoc: float = 0.0     # 0~1
    pdb_id: str | None = None
    resolution: float | None = None
    has_cocrystal_ligand: bool = False
    applicability: float = 0.5     # 0~1 수동 입력
    notes: str = ""
    scores: dict[str, float] = field(default_factory=dict)
    total: float = 0.0
    dockable: bool = False


def structure_score(
    pdb_id: str | None, resolution: float | None, has_ligand: bool, *, res_cutoff: float = 2.5
) -> float:
    """구조가 없으면 0. 해상도와 공결정 리간드 유무로 0~1."""
    if not pdb_id:
        return 0.0
    score = 0.4  # 구조 존재
    if resolution is not None:
        score += 0.3 * max(0.0, min(1.0, (res_cutoff + 0.5 - resolution) / 1.5))
    if has_ligand:
        score += 0.3  # redock 검증이 가능하다는 뜻이라 가치가 크다
    return round(min(score, 1.0), 4)


def literature_score(count: int, *, saturate_at: int = 200) -> float:
    """문헌 수는 로그 스케일. 100건과 120건의 차이는 의미가 없다."""
    if count <= 0:
        return 0.0
    return round(min(1.0, math.log1p(count) / math.log1p(saturate_at)), 4)


def score_candidate(c: Candidate, weights: dict[str, float] | None = None) -> Candidate:
    w = weights or DEFAULT_WEIGHTS
    parts = {
        "centrality": max(0.0, min(1.0, c.centrality)),
        "literature": literature_score(c.literature_count),
        "disease_assoc": max(0.0, min(1.0, c.disease_assoc)),
        "structure": structure_score(c.pdb_id, c.resolution, c.has_cocrystal_ligand),
        "applicability": max(0.0, min(1.0, c.applicability)),
    }
    c.scores = {k: round(v, 4) for k, v in parts.items()}
    c.total = round(sum(w[k] * v for k, v in parts.items()), 4)
    c.dockable = bool(c.pdb_id)
    return c


def rank_candidates(cands: list[Candidate], weights: dict[str, float] | None = None) -> list[Candidate]:
    scored = [score_candidate(c, weights) for c in cands]
    return sorted(scored, key=lambda c: -c.total)


def split_by_structure(cands: list[Candidate]) -> tuple[list[Candidate], list[Candidate]]:
    """(도킹 가능, 구조 없음). 두 번째 목록은 AlphaFold 모델 사용 여부를 따로 판단한다."""
    return [c for c in cands if c.dockable], [c for c in cands if not c.dockable]
