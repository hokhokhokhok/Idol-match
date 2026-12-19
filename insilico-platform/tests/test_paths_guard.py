import pytest

from common.paths import ImmutableWriteError, layout, write_guard


def test_raw_compound_dir_is_write_protected(repo_root):
    with pytest.raises(ImmutableWriteError):
        write_guard(repo_root / "data" / "compounds" / "raw" / "x.csv", repo_root)


def test_raw_pdb_is_write_protected(repo_root):
    with pytest.raises(ImmutableWriteError):
        write_guard(repo_root / "data" / "targets" / "2AM9" / "raw.pdb", repo_root)


def test_derived_target_files_are_allowed(repo_root):
    assert write_guard(repo_root / "data" / "targets" / "2AM9" / "receptor.pdbqt", repo_root)


def test_run_outputs_are_allowed(repo_root):
    assert write_guard(repo_root / "runs" / "R1" / "results" / "x.csv", repo_root)


def test_layout_paths(tmp_path):
    lay = layout(tmp_path)
    assert lay.results_dir("R1") == tmp_path / "runs" / "R1" / "results"
    lay.ensure_run("R1")
    assert lay.logs_dir("R1").is_dir()
