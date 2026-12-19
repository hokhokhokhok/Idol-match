import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture
def repo_root() -> Path:
    return ROOT


@pytest.fixture
def example_protocol(repo_root) -> Path:
    return repo_root / "protocol" / "SCALP-AR-2027-01.yaml"


@pytest.fixture
def tiny_pdb(tmp_path) -> Path:
    """단백질 2원자 + 리간드 TES 3원자짜리 최소 구조."""
    lines = [
        "ATOM      1  CA  ALA A 100      10.000  10.000  10.000  1.00 20.00           C",
        "ATOM      2  CA  GLY A 101      12.000  10.000  10.000  1.00 20.00           C",
        "HETATM    3  C1  TES A 900       0.000   0.000   0.000  1.00 20.00           C",
        "HETATM    4  C2  TES A 900       2.000   0.000   0.000  1.00 20.00           C",
        "HETATM    5  O1  TES A 900       0.000   4.000   0.000  1.00 20.00           O",
        "HETATM    6  O   HOH A 950      50.000  50.000  50.000  1.00 20.00           O",
        "END",
    ]
    p = tmp_path / "tiny.pdb"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
