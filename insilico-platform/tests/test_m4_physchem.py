import pytest
from rdkit import Chem

from m4_screen import physchem
from m4_screen.engine import parse_pose_table


def test_potts_guy_matches_published_formula():
    # 테스토스테론 근사: MW 288, logP 3.3
    assert physchem.potts_guy_logkp(288.4, 3.32) == pytest.approx(-2.10, abs=0.02)


def test_logkp_domain_flag_for_large_molecule():
    prof = physchem.profile("big", Chem.MolFromSmiles("C" * 40 + "O"), ["lipinski"])
    assert "logkp_out_of_domain" in prof.flags


def test_pains_hit_is_flagged_not_dropped():
    # 카테콜 계열 PAINS 적중 구조
    prof = physchem.profile("x", Chem.MolFromSmiles("Oc1ccc(/C=C/C(=O)c2ccc(O)c(O)c2)cc1"), ["pains"])
    assert "pains_hit" in prof.flags
    assert prof.descriptors["mw"] > 0          # 계산은 그대로 수행된다


def test_rules_are_flags_not_filters():
    prof = physchem.profile("caffeine", Chem.MolFromSmiles("Cn1cnc2c1c(=O)n(C)c(=O)n2C"),
                            ["lipinski", "veber", "pains", "brenk"])
    assert prof.descriptors["qed"] > 0
    assert "lipinski_fail" not in prof.flags


def test_druglike_score_bounded():
    for smi in ["CCO", "Cn1cnc2c1c(=O)n(C)c(=O)n2C", "C" * 30]:
        d = physchem.descriptors(Chem.MolFromSmiles(smi))
        assert 0.0 <= physchem.druglike_score(d) <= 1.0


def test_admet_proxy_is_always_low_confidence():
    d = physchem.descriptors(Chem.MolFromSmiles("Cn1cnc2c1c(=O)n(C)c(=O)n2C"))
    score, conf = physchem.admet_proxy_score(d, [])
    assert conf == "low_confidence" and 0.0 <= score <= 1.0


def test_pose_table_parsing():
    stdout = """
mode |   affinity | dist from best mode
-----+------------+----------------
   1       -8.213      0.000      0.000
   2       -7.900      1.234      2.345
"""
    poses = parse_pose_table(stdout)
    assert [p.pose for p in poses] == [1, 2]
    assert poses[0].affinity == -8.213
    assert poses[1].rmsd_ub == 2.345


def test_pose_table_parsing_empty_output_returns_nothing():
    assert parse_pose_table("error: could not read receptor") == []
