"""모듈 3 — 구조 데이터 구축·검증 (기획안 5장).

  python -m m3_structure fetch-pdb         --protocol P.yaml
  python -m m3_structure box               --protocol P.yaml [--pdb 2AM9]
  python -m m3_structure prepare-receptor  --protocol P.yaml --pdb 2AM9
  python -m m3_structure redock            --protocol P.yaml --pdb 2AM9
  python -m m3_structure prepare-ligands   --protocol P.yaml
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import urllib.error
import urllib.request
from pathlib import Path

from common import db, provenance
from common.cli import add_common_args, arg_config, build_dispatcher, load_protocol, resolve_run_id, write_json
from common.paths import write_guard

from . import structprep
from .ligprep import prepare_library

log = logging.getLogger("m3")

RCSB_URL = "https://files.rcsb.org/download/{pdb}.pdb"


def _targets(args: argparse.Namespace, protocol) -> list:
    if getattr(args, "pdb", None):
        return [protocol.target(args.pdb)]
    if not protocol.targets:
        log.error("protocol.targets 가 비어 있다. 모듈 2 리뷰 게이트를 먼저 통과시켜라")
        raise SystemExit(2)
    return list(protocol.targets)


# ---------------------------------------------------------------- fetch-pdb


def _fetch_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--pdb", help="단일 타겟만 받기")
    p.add_argument("--force", action="store_true", help="기존 raw.pdb 를 받은 적 없을 때만 의미 있음")


@arg_config(_fetch_args)
def fetch_pdb(args: argparse.Namespace) -> int:
    """RCSB 에서 원본 PDB 를 내려받는다. 이미 있으면 절대 덮어쓰지 않는다."""
    protocol = load_protocol(args)
    lay = args.layout
    rc = 0
    for t in _targets(args, protocol):
        dest = lay.raw_pdb(t.pdb)
        if dest.exists():
            log.info("%s 이미 있음 — 원본은 덮어쓰지 않는다 (%s)", t.pdb, dest)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = RCSB_URL.format(pdb=t.pdb)
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 - 고정 도메인
                body = resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            log.error("%s 내려받기 실패: %s (사내 방화벽에서 RCSB 가 막히는 경우가 있다)", t.pdb, exc)
            rc = 1
            continue
        tmp = dest.with_suffix(".pdb.part")
        tmp.write_bytes(body)
        tmp.replace(dest)
        log.info("%s → %s (%.1f KB, sha256 %s)", t.pdb, dest, len(body) / 1024,
                 provenance.sha256_file(dest)[:12])
    return rc


# ---------------------------------------------------------------- box


def _box_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--pdb", help="단일 타겟만")


@arg_config(_box_args)
def box(args: argparse.Namespace) -> int:
    """결합부위 박스를 계산해 data/targets/<PDB>/box.json 에 쓴다."""
    protocol = load_protocol(args)
    lay = args.layout
    rc = 0
    for t in _targets(args, protocol):
        raw = lay.raw_pdb(t.pdb)
        if not raw.exists():
            log.error("%s: %s 가 없다. 먼저 fetch-pdb 를 돌려라", t.pdb, raw)
            rc = 1
            continue
        atoms = structprep.parse_pdb(raw)
        try:
            payload = structprep.compute_box(atoms, t.site, protocol.docking.box, chain=t.chain)
        except (ValueError, structprep.MissingDependency) as exc:
            log.error("%s 박스 계산 실패: %s", t.pdb, exc)
            rc = 1
            continue
        payload |= {"pdb": t.pdb, "uniprot": t.uniprot, "source_sha256": provenance.sha256_file(raw)}
        out = write_json(lay.box_json(t.pdb), payload, root=lay.root)
        log.info("%s center=%s size=%s (%s) → %s", t.pdb, payload["center"], payload["size"],
                 payload["basis"], out)
    return rc


# ---------------------------------------------------------------- prepare-receptor


def _receptor_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--pdb", required=True)


@arg_config(_receptor_args)
def prepare_receptor(args: argparse.Namespace) -> int:
    """정리·결측 보완·양성자화를 거쳐 receptor.pdbqt 를 만든다 (PDBFixer/OpenMM 필요)."""
    protocol = load_protocol(args)
    lay = args.layout
    t = protocol.target(args.pdb)
    raw = lay.raw_pdb(t.pdb)
    if not raw.exists():
        log.error("%s 가 없다. 먼저 fetch-pdb", raw)
        return 1

    try:
        from pdbfixer import PDBFixer  # type: ignore
        from openmm.app import PDBFile  # type: ignore
    except ImportError:
        log.error(
            "PDBFixer/OpenMM 미설치. 스프린트 1 의 단백질 준비는 이 두 패키지가 필요하다:\n"
            "  conda install -c conda-forge pdbfixer openmm propka\n"
            "설치 전에는 box 계산까지만 가능하다."
        )
        return 3

    keep = {k.upper() for k in t.keep_hetatms}
    fixer = PDBFixer(filename=str(raw))
    fixer.removeHeterogens(keepWater=False)  # keep 목록은 아래에서 되돌린다
    fixer.findMissingResidues()
    # 말단 결측은 복원하지 않는다 (루프 모델링은 별도 판단 사항)
    chains = list(fixer.topology.chains())
    fixer.missingResidues = {
        k: v for k, v in fixer.missingResidues.items()
        if 0 < k[1] < len(list(chains[k[0]].residues()))
    }
    fixer.findMissingAtoms()
    fixer.addMissingAtoms()
    fixer.addMissingHydrogens(protocol.prep.ph)

    interim = lay.target_dir(t.pdb) / "receptor_prepared.pdb"
    write_guard(interim, lay.root)
    with interim.open("w", encoding="utf-8") as fh:
        PDBFile.writeFile(fixer.topology, fixer.positions, fh, keepIds=True)
    log.info("정리·양성자화 완료 (pH %.1f) → %s", protocol.prep.ph, interim)
    if keep:
        log.warning("keep_hetatms %s 는 PDBFixer removeHeterogens 로 제거되었다. "
                    "보조인자 보존이 필요하면 원본에서 수동 병합하라", sorted(keep))

    out = lay.receptor(t.pdb)
    if _pdb_to_pdbqt(interim, out):
        log.info("receptor → %s", out)
        return 0
    log.error("PDBQT 변환 도구(obabel/prepare_receptor4.py)가 없다. "
              "conda install -c conda-forge openbabel 후 재실행하라")
    return 3


def _pdb_to_pdbqt(src: Path, dest: Path) -> bool:
    import shutil
    import subprocess

    obabel = shutil.which("obabel")
    if not obabel:
        return False
    res = subprocess.run(
        [obabel, str(src), "-O", str(dest), "-xr", "--partialcharge", "gasteiger"],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        log.error("obabel 실패: %s", res.stderr.strip()[:500])
        return False
    return dest.exists()


# ---------------------------------------------------------------- redock


def _redock_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--pdb", required=True)


@arg_config(_redock_args)
def redock(args: argparse.Namespace) -> int:
    """공결정 리간드를 빼서 다시 도킹하고 RMSD 로 구조를 검증한다. fail 이면 exit 1."""
    from m4_screen.engine import EngineUnavailable, get_engine

    protocol = load_protocol(args)
    lay = args.layout
    t = protocol.target(args.pdb)
    receptor, box_json = lay.receptor(t.pdb), lay.box_json(t.pdb)
    for p in (receptor, box_json):
        if not p.exists():
            log.error("%s 가 없다. prepare-receptor / box 를 먼저 돌려라", p)
            return 1

    try:
        engine = get_engine(protocol.docking)
    except EngineUnavailable as exc:
        log.error("%s", exc)
        return 3

    report = engine.redock(
        receptor=receptor,
        raw_pdb=lay.raw_pdb(t.pdb),
        target=t,
        box=json.loads(box_json.read_text(encoding="utf-8")),
        workdir=lay.target_dir(t.pdb) / "redock",
    )
    verdict = structprep.redock_verdict(
        report["rmsd"], t, protocol.validation.redock_warn_rmsd, protocol.validation.redock_fail_rmsd
    )
    report |= {"verdict": verdict, "pdb": t.pdb, "rmsd_max": t.redock_rmsd_max}
    write_json(lay.redock_report(t.pdb), report, root=lay.root)
    log.info("%s redock RMSD %.2f Å → %s", t.pdb, report["rmsd"], verdict.upper())
    if verdict == "fail":
        log.error("구조 미검증. 이 타겟의 모든 하위 결과에 플래그가 붙고 순위에 쓰이지 않는다")
        return 1
    return 0


# ---------------------------------------------------------------- prepare-ligands


def _ligand_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--source", type=Path, default=None, help="protocol.library.source 를 덮어씀")
    p.add_argument("--limit", type=int, default=None, help="앞에서 N건만 (스모크용)")
    p.add_argument("--no-3d", action="store_true", help="3D 생성 없이 판정·QC 만")


@arg_config(_ligand_args)
def prepare_ligands(args: argparse.Namespace) -> int:
    """CSV(SMILES) → 표준화 → 중복 제거 → 3D → 구조파일. 제외 건은 사유와 함께 전건 기록."""
    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    lay.ensure_run(run_id)

    src = args.source or (lay.root / protocol.library.source)
    if not src.exists():
        log.error("화합물 CSV 가 없다: %s", src)
        return 1

    rows: list[tuple[str, str]] = []
    with src.open(encoding=protocol.library.encoding, newline="") as fh:
        reader = csv.DictReader(fh)
        missing = {protocol.library.id_column, protocol.library.smiles_column} - set(reader.fieldnames or [])
        if missing:
            log.error("CSV 에 필요한 컬럼이 없다: %s (있는 컬럼: %s)", sorted(missing), reader.fieldnames)
            return 1
        for row in reader:
            rows.append((row[protocol.library.id_column], row[protocol.library.smiles_column] or ""))
    if args.limit:
        rows = rows[: args.limit]

    log.info("입력 %d건 — 표준화 시작 (pH %.1f, seed %d)", len(rows), protocol.prep.ph, protocol.prep.embed_seed)
    records, summary = prepare_library(
        rows, protocol.prep, lay.prepared_compounds / run_id, write_3d=not args.no_3d
    )

    qc_path = write_guard(lay.results_dir(run_id) / "ligand_qc.csv", lay.root)
    fields = list(records[0].as_row().keys()) if records else []
    with qc_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in records:
            writer.writerow(r.as_row())

    write_json(
        lay.results_dir(run_id) / "ligand_prep_summary.json",
        {
            "run_id": run_id,
            "source": str(src),
            "source_sha256": provenance.sha256_file(src),
            "total": summary.total,
            "dockable": summary.dockable,
            "non_dockable": summary.non_dockable,
            "duplicates_collapsed": summary.duplicates_collapsed,
            "reasons": summary.reasons,
            "prep_requested": protocol.prep.model_dump(mode="json"),
            "fallbacks_applied": summary.fallbacks,
        },
        root=lay.root,
    )

    with db.connect(lay.db) as conn:
        if not db.fetch(conn, "SELECT 1 FROM runs WHERE run_id = ?", (run_id,)):
            db.upsert(conn, "runs", {
                "run_id": run_id, "project_id": protocol.project.id,
                "protocol_yaml": protocol.canonical_json(), "status": "running",
                **provenance.collect(protocol, lay.root, [src]),
            })
        db.insert_many(conn, "compounds", [
            {
                "run_id": run_id, "cmpd_id": r.cmpd_id, "source_id": r.source_id,
                "smiles_raw": r.smiles_raw, "smiles_clean": r.smiles_clean,
                "inchikey": r.inchikey, "dockable": int(r.dockable),
                "reason": r.reason, "representative_of": r.representative_of,
            }
            for r in records
        ])

    print(f"총 {summary.total}건 → 도킹 가능 {summary.dockable}건 / 제외 {summary.non_dockable}건 "
          f"/ 중복 통합 {summary.duplicates_collapsed}건")
    for reason, n in sorted(summary.reasons.items(), key=lambda kv: -kv[1]):
        print(f"  {reason:38s} {n:4d}")
    for key, note in summary.fallbacks.items():
        print(f"  ⚠ {key}: {note}")
    print(f"전건 기록: {qc_path}", file=sys.stderr)
    return 0


main = build_dispatcher(
    "m3_structure",
    "구조 데이터 구축·검증",
    {
        "fetch-pdb": fetch_pdb,
        "box": box,
        "prepare-receptor": prepare_receptor,
        "redock": redock,
        "prepare-ligands": prepare_ligands,
    },
)

if __name__ == "__main__":
    raise SystemExit(main(None))
