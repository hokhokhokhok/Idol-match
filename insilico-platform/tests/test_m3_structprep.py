import pytest

from common.schema import Box, Site, SiteMode, Target
from m3_structure import structprep


def test_parse_pdb_reads_atoms_and_hetatms(tiny_pdb):
    atoms = structprep.parse_pdb(tiny_pdb)
    assert len(atoms) == 6
    assert sum(a.is_hetatm for a in atoms) == 4


def test_box_centers_on_cocrystal_ligand(tiny_pdb):
    atoms = structprep.parse_pdb(tiny_pdb)
    site = Site(mode=SiteMode.COCRYSTAL_LIGAND, ligand="TES")
    box = structprep.compute_box(atoms, site, Box(padding=8.0))
    assert box["center"] == [1.0, 2.0, 0.0]        # (0..2, 0..4, 0..0) 의 중심
    assert box["size"] == [18.0, 20.0, 16.0]      # span + 2·padding
    assert "cocrystal_ligand:TES" in box["basis"]


def test_missing_het_code_lists_candidates(tiny_pdb):
    atoms = structprep.parse_pdb(tiny_pdb)
    with pytest.raises(ValueError, match="TES"):
        structprep.compute_box(atoms, Site(mode=SiteMode.COCRYSTAL_LIGAND, ligand="DHT"), Box())


def test_waters_are_stripped_but_kept_list_is_preserved(tiny_pdb):
    atoms = structprep.parse_pdb(tiny_pdb)
    kept, removed = structprep.strip_hetatms(atoms, keep=[])
    assert removed == {"HOH": 1}
    assert all(a.resname != "HOH" for a in kept)
    kept2, removed2 = structprep.strip_hetatms(atoms, keep=["HOH"])
    assert removed2 == {} and len(kept2) == 6


def test_explicit_box_uses_given_center(tiny_pdb):
    atoms = structprep.parse_pdb(tiny_pdb)
    site = Site(mode=SiteMode.EXPLICIT, center=(1.0, 2.0, 3.0))
    box = structprep.compute_box(atoms, site, Box(size=(20.0, 20.0, 20.0)))
    assert box["center"] == [1.0, 2.0, 3.0] and box["size"] == [20.0, 20.0, 20.0]


def test_fpocket_mode_fails_loudly_when_unavailable(tiny_pdb):
    atoms = structprep.parse_pdb(tiny_pdb)
    with pytest.raises(structprep.MissingDependency):
        structprep.compute_box(atoms, Site(mode=SiteMode.FPOCKET), Box())


def _target(rmsd_max=2.0):
    return Target(uniprot="P10275", pdb="2AM9",
                  site=Site(mode=SiteMode.COCRYSTAL_LIGAND, ligand="TES"), redock_rmsd_max=rmsd_max)


@pytest.mark.parametrize(("rmsd", "expected"), [(0.8, "pass"), (2.0, "pass"), (2.5, "warn"), (3.5, "fail")])
def test_redock_verdict_thresholds(rmsd, expected):
    assert structprep.redock_verdict(rmsd, _target(), warn=2.0, fail=3.0) == expected


def test_stricter_per_target_threshold_wins():
    assert structprep.redock_verdict(1.8, _target(rmsd_max=1.5), warn=2.0, fail=3.0) == "warn"
