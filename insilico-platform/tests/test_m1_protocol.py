import pytest
import yaml
from pydantic import ValidationError

from common.schema import Protocol


def test_example_protocol_is_valid(example_protocol):
    p = Protocol.load(example_protocol)
    assert p.project.id == "SCALP-AR-2027-01"
    assert p.targets[0].pdb == "2AM9"
    assert p.targets[0].site.ligand == "TES"
    assert len(p.protocol_sha) == 64


def test_protocol_sha_is_stable_under_key_reordering(example_protocol, tmp_path):
    raw = yaml.safe_load(example_protocol.read_text(encoding="utf-8"))
    shuffled = dict(reversed(list(raw.items())))
    out = tmp_path / "reordered.yaml"
    out.write_text(yaml.safe_dump(shuffled, allow_unicode=True), encoding="utf-8")
    assert Protocol.load(out).protocol_sha == Protocol.load(example_protocol).protocol_sha


def test_run_id_contains_project_and_hash(example_protocol):
    from common.provenance import make_run_id

    p = Protocol.load(example_protocol)
    run_id = make_run_id(p)
    assert run_id.startswith("SCALP-AR-2027-01_")
    assert run_id.endswith(p.config_hash)


def _base(**over):
    base = {
        "project": {"id": "T-1", "objective": "테스트 목적", "owner": "팀"},
        "library": {"source": "data/compounds/raw/x.csv"},
    }
    base.update(over)
    return base


def test_weights_must_sum_to_one():
    with pytest.raises(ValidationError, match="합이 1.0"):
        Protocol.model_validate(_base(scoring={"weights": {"affinity": 0.9, "admet": 0.9,
                                                           "druglike": 0.0, "novelty": 0.0}}))


def test_zero_embed_seed_rejected():
    with pytest.raises(ValidationError, match="비결정적"):
        Protocol.model_validate(_base(prep={"embed_seed": 0}))


def test_cocrystal_site_requires_ligand():
    with pytest.raises(ValidationError, match="HET code"):
        Protocol.model_validate(_base(targets=[
            {"uniprot": "P10275", "pdb": "2AM9", "site": {"mode": "cocrystal_ligand"}}
        ]))


def test_unknown_key_is_rejected():
    with pytest.raises(ValidationError):
        Protocol.model_validate(_base(dockign={"engine": "smina"}))


def test_redock_thresholds_ordered():
    with pytest.raises(ValidationError, match="redock_warn_rmsd"):
        Protocol.model_validate(_base(validation={"redock_warn_rmsd": 3.0, "redock_fail_rmsd": 2.0}))


def test_duplicate_targets_rejected():
    t = {"uniprot": "P10275", "pdb": "2AM9", "site": {"mode": "cocrystal_ligand", "ligand": "TES"}}
    with pytest.raises(ValidationError, match="중복"):
        Protocol.model_validate(_base(targets=[t, dict(t)]))


def test_replicate_seeds_are_derived_not_random(example_protocol):
    p = Protocol.load(example_protocol)
    assert p.docking.replicate_seeds == [20271201, 20272201, 20273201]
