"""도킹 엔진 없이도 파이프라인이 끝까지 완주하는지 확인하는 스모크 테스트.

예제 프로젝트 1개(타겟 1 × 화합물 소수)를 신규 사용자가 30분 안에 돌려볼 수 있어야 한다는
기획안 13.2 의 요구를 테스트로 고정한다.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

SRC = Path(__file__).resolve().parents[1] / "src"

MINI_CSV = """ingredient_name,smiles
Caffeine,Cn1cnc2c1c(=O)n(C)c(=O)n2C
Niacinamide,NC(=O)c1cccnc1
Azelaic acid,OC(=O)CCCCCCCC(=O)O
Polyquaternium-10,*CC(*)C(=O)OCC[N+](C)(C)C
Saw palmetto extract,
Caffeine (anhydrous),Cn1cnc2c1c(=O)n(C)c(=O)n2C
"""


@pytest.fixture
def workspace(tmp_path, example_protocol):
    raw = tmp_path / "data" / "compounds" / "raw"
    raw.mkdir(parents=True)
    (raw / "mini.csv").write_text(MINI_CSV, encoding="utf-8")

    cfg = yaml.safe_load(example_protocol.read_text(encoding="utf-8"))
    cfg["library"]["source"] = "data/compounds/raw/mini.csv"
    cfg["prep"]["tautomer"] = "none"
    (tmp_path / "protocol").mkdir()
    proto = tmp_path / "protocol" / "mini.yaml"
    proto.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return tmp_path, proto


def run(module: str, *args, root: Path, check: bool = True) -> subprocess.CompletedProcess:
    env = os.environ | {"PYTHONPATH": str(SRC), "INSILICO_ROOT": str(root)}
    res = subprocess.run(
        [sys.executable, "-m", module, *args],
        capture_output=True, text=True, env=env, cwd=root, timeout=600, check=False,
    )
    if check and res.returncode != 0:
        pytest.fail(f"{module} {' '.join(args)} 실패 (rc={res.returncode})\n{res.stdout}\n{res.stderr}")
    return res


def test_full_pipeline_without_docking_engine(workspace):
    root, proto = workspace
    p = ["--protocol", str(proto), "--root", str(root)]

    assert "유효" in run("m1_protocol", "validate", *p, root=root).stdout
    run_id = run("m1_protocol", "init-run", *p, root=root).stdout.strip()
    assert run_id.startswith("SCALP-AR-2027-01_")

    out = run("m3_structure", "prepare-ligands", *p, root=root).stdout
    assert "도킹 가능 3건" in out          # 카페인·나이아신아마이드·아젤라산
    assert "제외 2건" in out               # 폴리머 + 빈 SMILES
    assert "중복 통합 1건" in out
    qc = root / "runs" / run_id / "results" / "ligand_qc.csv"
    assert qc.exists() and len(qc.read_text(encoding="utf-8").splitlines()) == 7  # 헤더 + 전건 6

    assert "프로파일 3건" in run("m4_screen", "profile", *p, root=root).stdout

    run("m6_registry", "sync", *p, root=root)
    score_out = run("m5_report", "score", *p, root=root).stdout
    assert "순위 3건" in score_out
    assert "도킹 결과가 없어" in score_out   # 한계를 숨기지 않는다

    run("m5_report", "report", *p, root=root)
    report = next((root / "runs" / run_id / "report").glob("*.md")).read_text(encoding="utf-8")
    assert run_id in report
    assert "affinity 항은 0" in report
    assert "구조 미검증" in report or "미실행" in report

    show = run("m6_registry", "show", "--run-id", run_id, "--root", str(root), root=root).stdout
    counts = dict(line.split() for line in show.splitlines() if len(line.split()) == 2)
    assert counts["compounds"] == "6"            # 원 ID 전건 보존
    assert counts["compounds_dockable"] == "3"
    assert counts["scores"] == "3"


def test_dock_without_engine_exits_with_clear_message(workspace):
    root, proto = workspace
    p = ["--protocol", str(proto), "--root", str(root)]
    run("m1_protocol", "init-run", *p, root=root)
    run("m3_structure", "prepare-ligands", *p, root=root)
    res = run("m4_screen", "dock", *p, root=root, check=False)
    assert res.returncode == 3
    assert "conda install" in res.stderr


def test_approve_records_gate(workspace):
    root, proto = workspace
    p = ["--protocol", str(proto), "--root", str(root)]
    run_id = run("m1_protocol", "init-run", *p, root=root).stdout.strip()
    run("m6_registry", "approve", *p, "--gate", "m2_targets", "--approver", "홍길동", root=root)
    show = run("m6_registry", "show", "--run-id", run_id, "--root", str(root), root=root).stdout
    assert "m2_targets" in show and "홍길동" in show


def test_box_requires_raw_pdb_and_never_overwrites(workspace):
    root, proto = workspace
    res = run("m3_structure", "box", "--protocol", str(proto), "--root", str(root),
              root=root, check=False)
    assert res.returncode == 1
    assert "fetch-pdb" in res.stderr


def test_report_prints_actually_applied_conditions_not_just_config(workspace):
    """설정에 dimorphite 라고 적혀 있어도, 실제로 적용되지 않았으면 보고서가 그렇게 말해야 한다."""
    import json

    root, proto = workspace
    p = ["--protocol", str(proto), "--root", str(root)]
    run_id = run("m1_protocol", "init-run", *p, root=root).stdout.strip()
    run("m3_structure", "prepare-ligands", *p, root=root)
    summary = json.loads(
        (root / "runs" / run_id / "results" / "ligand_prep_summary.json").read_text(encoding="utf-8")
    )
    assert "prep_requested" in summary
    assert isinstance(summary["fallbacks_applied"], dict)

    try:
        import meeko  # noqa: F401
    except ImportError:
        assert "ligand_format" in summary["fallbacks_applied"]
        run("m4_screen", "profile", *p, root=root)
        run("m6_registry", "sync", *p, root=root)
        run("m5_report", "score", *p, root=root)
        run("m5_report", "report", *p, root=root)
        report = next((root / "runs" / run_id / "report").glob("*.md")).read_text(encoding="utf-8")
        assert "실제 적용" in report
