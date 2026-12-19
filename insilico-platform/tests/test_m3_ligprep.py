from rdkit import Chem

from common.schema import Prep
from m3_structure import ligprep


def test_polymer_is_rejected():
    mol, reason = ligprep.standardize("*CC(*)C(=O)OCC[N+](C)(C)C", Prep())
    assert mol is None and reason == ligprep.POLYMER


def test_empty_smiles_is_rejected():
    assert ligprep.standardize("", Prep())[1] == ligprep.EMPTY_SMILES


def test_unparseable_smiles_is_rejected():
    assert ligprep.standardize("C1CC", Prep())[1] == ligprep.PARSE_FAILED


def test_true_mixture_is_rejected():
    mol, reason = ligprep.standardize("OC(=O)CCCCCCCC(=O)O.CC(=O)Nc1ccc(O)cc1", Prep())
    assert mol is None and reason == ligprep.MIXTURE


def test_salt_is_stripped_not_rejected():
    mol, reason = ligprep.standardize("Cc1ncc(CO)c(CO)c1O.Cl", Prep())
    assert reason is None
    assert "Cl" not in Chem.MolToSmiles(mol)


def test_too_many_rotatable_bonds_is_rejected():
    long_chain = "C" * 30
    assert ligprep.standardize(long_chain, Prep(max_rotatable_bonds=10))[1] == ligprep.TOO_FLEXIBLE


def test_charge_is_neutralized():
    mol, reason = ligprep.standardize("CC(=O)[O-]", Prep())
    assert reason is None
    assert Chem.GetFormalCharge(mol) == 0


def test_duplicate_inchikey_keeps_both_rows_but_computes_once():
    rows = [("Caffeine", "Cn1cnc2c1c(=O)n(C)c(=O)n2C"),
            ("Caffeine (anhydrous)", "Cn1cnc2c1c(=O)n(C)c(=O)n2C")]
    recs, summary = ligprep.prepare_library(rows, Prep(), out_dir=None, write_3d=False)
    assert len(recs) == 2                      # 원 ID 는 모두 보존
    assert summary.dockable == 1               # 대표 1건만 계산
    assert summary.duplicates_collapsed == 1
    assert recs[1].reason == ligprep.DUPLICATE
    assert recs[1].representative_of == "Caffeine"


def test_3d_generation_is_deterministic(tmp_path):
    rows = [("Niacinamide", "NC(=O)c1cccnc1")]
    prep = Prep(tautomer="none", embed_seed=1234)
    out1, out2 = tmp_path / "a", tmp_path / "b"
    recs1, _ = ligprep.prepare_library(rows, prep, out1)
    recs2, _ = ligprep.prepare_library(rows, prep, out2)
    assert recs1[0].dockable and recs2[0].dockable
    assert (out1 / recs1[0].structure_path.rsplit("/", 1)[-1]).read_text() == \
           (out2 / recs2[0].structure_path.rsplit("/", 1)[-1]).read_text()


def test_id_normalization_is_filename_safe():
    assert ligprep.normalize_id("Azelaic acid + blend (50%)") == "Azelaic_acid___blend__50"
