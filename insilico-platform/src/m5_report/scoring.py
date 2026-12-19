"""통합 해석·우선순위 (기획안 7장).

핵심 함정: 타겟 A의 -9.0과 타겟 B의 -9.0은 같은 의미가 아니다. 포켓 크기·소수성이
다르면 점수 스케일 자체가 달라진다. 그래서 정규화 → 리간드 효율 → 그 뒤에야 합산.
"""

from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass, field

from common.schema import Scoring

log = logging.getLogger("m5.scoring")


@dataclass
class TargetStats:
    target: str
    n: int
    mean: float
    sd: float
    basis: str  # decoy_z | library_z

    def z(self, affinity: float) -> float:
        """결합에너지는 음수가 좋다. 부호를 뒤집어 '클수록 좋음'으로 만든다."""
        if self.sd <= 1e-9:
            return 0.0
        return -(affinity - self.mean) / self.sd


def target_stats(
    affinities: dict[str, list[float]], decoys: dict[str, list[float]] | None, normalize: str
) -> dict[str, TargetStats]:
    stats: dict[str, TargetStats] = {}
    for target, vals in affinities.items():
        pool, basis = vals, "library_z"
        if normalize == "decoy_z" and decoys and decoys.get(target):
            pool, basis = decoys[target], "decoy_z"
        elif normalize == "decoy_z":
            log.warning("%s: 디코이가 없어 library_z 로 하향한다. 보고서에 그대로 표기된다", target)
        if len(pool) < 2:
            stats[target] = TargetStats(target, len(pool), pool[0] if pool else 0.0, 0.0, basis)
            continue
        stats[target] = TargetStats(
            target, len(pool), statistics.mean(pool), statistics.pstdev(pool), basis
        )
    return stats


def ligand_efficiency(affinity: float, heavy_atoms: int) -> float | None:
    """LE = -ΔG / 중원자수. 큰 분자가 단지 커서 상위에 오는 현상을 걸러낸다."""
    if heavy_atoms <= 0:
        return None
    return round(-affinity / heavy_atoms, 4)


def lipophilic_efficiency(affinity: float, clogp: float) -> float:
    """LLE ≈ pActivity − logP. 도킹 점수에서 pKd 를 근사(ΔG = -1.364·pKd)해 쓴다."""
    pkd = -affinity / 1.364
    return round(pkd - clogp, 4)


@dataclass
class CompoundScore:
    cmpd_id: str
    z_affinity: float
    admet_score: float
    druglike_score: float
    novelty_score: float
    confidence_factor: float
    priority: float
    tier: str
    flags: list[str] = field(default_factory=list)
    per_target_z: dict[str, float] = field(default_factory=dict)
    best_le: float | None = None


def confidence_factor(low_conf_fraction: float, floor: float) -> float:
    """low_confidence 예측 비중에 따라 floor~1.0 사이로 감쇠."""
    return round(max(floor, 1.0 - (1.0 - floor) * low_conf_fraction), 4)


def priority(
    cmpd_id: str,
    per_target_z: dict[str, float],
    admet: float,
    druglike: float,
    novelty: float,
    low_conf_fraction: float,
    flags: list[str],
    config: Scoring,
    *,
    best_le: float | None = None,
    aggregate: str = "mean",
) -> CompoundScore:
    zs = list(per_target_z.values())
    if not zs:
        z = 0.0
    elif aggregate == "max":
        z = max(zs)
    else:
        z = statistics.mean(zs)

    w = config.weights
    cf = confidence_factor(low_conf_fraction, config.confidence_floor)
    raw = w.affinity * z + w.admet * admet + w.druglike * druglike + w.novelty * novelty
    blocked = [f for f in flags if f in config.flags_block]
    return CompoundScore(
        cmpd_id=cmpd_id,
        z_affinity=round(z, 4),
        admet_score=round(admet, 4),
        druglike_score=round(druglike, 4),
        novelty_score=round(novelty, 4),
        confidence_factor=cf,
        priority=round(raw * cf, 4),
        tier="demoted" if blocked else "primary",
        flags=flags,
        per_target_z={k: round(v, 4) for k, v in per_target_z.items()},
        best_le=best_le,
    )


def rank(scores: list[CompoundScore]) -> list[CompoundScore]:
    """primary 구간을 먼저, demoted 를 뒤에. 구간 안에서만 priority 로 정렬한다."""
    return sorted(scores, key=lambda s: (s.tier != "primary", -s.priority))


def enrichment_factor(ranked_labels: list[int], fraction: float = 0.01) -> float | None:
    """EF_x% — 상위 x% 안의 활성 비율 / 전체 활성 비율. ranked_labels: 1=활성, 0=비활성."""
    n = len(ranked_labels)
    actives = sum(ranked_labels)
    if n == 0 or actives == 0:
        return None
    top_n = max(1, int(round(n * fraction)))
    top_actives = sum(ranked_labels[:top_n])
    return round((top_actives / top_n) / (actives / n), 3)


def roc_auc(scores: list[float], labels: list[int]) -> float | None:
    """Mann-Whitney U 기반 AUC. 외부 의존성 없이 계산한다."""
    pairs = sorted(zip(scores, labels), key=lambda x: x[0])
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        return None
    rank_sum, i = 0.0, 0
    ranks: list[float] = [0.0] * len(pairs)
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    for r, (_, label) in zip(ranks, pairs):
        if label == 1:
            rank_sum += r
    return round((rank_sum - pos * (pos + 1) / 2) / (pos * neg), 4)
