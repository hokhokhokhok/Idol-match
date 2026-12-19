import pytest

from common.schema import Scoring
from m5_report import scoring


def test_target_scales_are_normalized_before_combining():
    """타겟 A의 -9.0과 B의 -9.0은 같은 의미가 아니다 (기획안 7.1)."""
    stats = scoring.target_stats(
        {"A": [-9.0, -8.0, -7.0], "B": [-6.0, -5.0, -4.0]}, decoys=None, normalize="library_z"
    )
    assert stats["A"].z(-9.0) == pytest.approx(stats["B"].z(-6.0))
    assert stats["A"].z(-9.0) > 0  # 분포에서 좋은 쪽이면 양수


def test_decoy_basis_is_used_when_available():
    stats = scoring.target_stats({"A": [-9.0, -8.0]}, decoys={"A": [-6.0, -5.0, -4.0]},
                                 normalize="decoy_z")
    assert stats["A"].basis == "decoy_z"


def test_falls_back_to_library_z_and_says_so():
    stats = scoring.target_stats({"A": [-9.0, -8.0]}, decoys={}, normalize="decoy_z")
    assert stats["A"].basis == "library_z"


def test_ligand_efficiency_penalizes_mere_size():
    big = scoring.ligand_efficiency(-10.0, 50)
    small = scoring.ligand_efficiency(-8.0, 20)
    assert small > big


def test_blocking_flags_demote_instead_of_dropping():
    cfg = Scoring()
    s = scoring.priority("x", {"A": 3.0}, admet=1.0, druglike=1.0, novelty=1.0,
                         low_conf_fraction=0.0, flags=["pains_hit"], config=cfg)
    assert s.tier == "demoted"
    assert s.priority > 0            # 점수는 남는다. 버리지 않는다


def test_ranking_puts_primary_before_demoted():
    cfg = Scoring()
    good_but_flagged = scoring.priority("flagged", {"A": 5.0}, 1.0, 1.0, 1.0, 0.0, ["pains_hit"], cfg)
    weak_but_clean = scoring.priority("clean", {"A": 0.1}, 0.1, 0.1, 0.1, 0.0, [], cfg)
    assert [s.cmpd_id for s in scoring.rank([good_but_flagged, weak_but_clean])] == ["clean", "flagged"]


def test_confidence_factor_floors_at_configured_value():
    assert scoring.confidence_factor(1.0, 0.6) == 0.6
    assert scoring.confidence_factor(0.0, 0.6) == 1.0


def test_weights_come_from_protocol():
    cfg = Scoring.model_validate({"weights": {"affinity": 1.0, "admet": 0.0,
                                              "druglike": 0.0, "novelty": 0.0}})
    s = scoring.priority("x", {"A": 2.0}, admet=1.0, druglike=1.0, novelty=1.0,
                         low_conf_fraction=0.0, flags=[], config=cfg)
    assert s.priority == pytest.approx(2.0)


def test_enrichment_factor_detects_good_ranking():
    labels = [1] * 5 + [0] * 95
    assert scoring.enrichment_factor(labels, 0.05) == pytest.approx(20.0)
    assert scoring.enrichment_factor([0] * 95 + [1] * 5, 0.05) == 0.0


def test_roc_auc_perfect_and_random():
    assert scoring.roc_auc([1.0, 2.0, 3.0, 4.0], [0, 0, 1, 1]) == 1.0
    assert scoring.roc_auc([1.0, 1.0, 1.0, 1.0], [0, 1, 0, 1]) == 0.5


def test_aggregate_max_favors_single_target_specificity():
    cfg = Scoring()
    mean_s = scoring.priority("x", {"A": 3.0, "B": -1.0}, 0.0, 0.0, 0.0, 0.0, [], cfg, aggregate="mean")
    max_s = scoring.priority("x", {"A": 3.0, "B": -1.0}, 0.0, 0.0, 0.0, 0.0, [], cfg, aggregate="max")
    assert max_s.priority > mean_s.priority
