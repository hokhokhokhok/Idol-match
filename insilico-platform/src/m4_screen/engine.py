"""도킹 엔진 래퍼 (기획안 6.3).

엔진 교체 가능성을 위해 얇은 인터페이스만 둔다. 설치되지 않은 엔진은
EngineUnavailable 로 즉시 멈춘다 — 다른 엔진으로 조용히 바꿔 돌리면 결과 비교가 깨진다.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from common.schema import Docking, Target

log = logging.getLogger("m4.engine")

# smina/vina 출력 테이블: "   1       -8.2      0.000      0.000"
_POSE_RE = re.compile(r"^\s*(\d+)\s+(-?\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s*$")


class EngineUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Pose:
    pose: int
    affinity: float
    rmsd_lb: float
    rmsd_ub: float


def parse_pose_table(stdout: str) -> list[Pose]:
    """엔진 표준출력에서 포즈 테이블을 뽑는다. 파싱은 엔진 실행과 분리해 단위 테스트한다."""
    poses: list[Pose] = []
    for line in stdout.splitlines():
        m = _POSE_RE.match(line)
        if m:
            poses.append(Pose(int(m[1]), float(m[2]), float(m[3]), float(m[4])))
    return poses


@dataclass
class DockingEngine:
    binary: str
    config: Docking

    @property
    def name(self) -> str:
        return self.config.engine

    def _base_cmd(self, receptor: Path, ligand: Path, out: Path, box: dict, seed: int) -> list[str]:
        cx, cy, cz = box["center"]
        sx, sy, sz = box["size"]
        cmd = [
            self.binary,
            "--receptor", str(receptor),
            "--ligand", str(ligand),
            "--out", str(out),
            "--center_x", f"{cx}", "--center_y", f"{cy}", "--center_z", f"{cz}",
            "--size_x", f"{sx}", "--size_y", f"{sy}", "--size_z", f"{sz}",
            "--exhaustiveness", str(self.config.exhaustiveness),
            "--num_modes", str(self.config.num_modes),
            "--seed", str(seed),
            "--cpu", str(self.config.cpu_per_job),
        ]
        if self.config.scoring != "default" and self.name == "smina":
            cmd += ["--scoring", self.config.scoring]
        return cmd

    def dock(
        self, *, receptor: Path, ligand: Path, out: Path, box: dict, seed: int, timeout: int = 3600
    ) -> list[Pose]:
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = self._base_cmd(receptor, ligand, out, box, seed)
        log.debug("$ %s", " ".join(cmd))
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"{self.name} 실패 (rc={res.returncode}): {res.stderr.strip()[:800]}")
        (out.with_suffix(".log")).write_text(res.stdout, encoding="utf-8")
        poses = parse_pose_table(res.stdout)
        if not poses:
            raise RuntimeError(f"{self.name} 출력에서 포즈를 읽지 못했다: {out.with_suffix('.log')}")
        return poses

    def redock(
        self, *, receptor: Path, raw_pdb: Path, target: Target, box: dict, workdir: Path
    ) -> dict:
        """공결정 리간드를 추출해 다시 도킹하고 RMSD 를 측정한다."""
        from m3_structure import structprep

        if not target.site.ligand:
            raise ValueError("redock 은 공결정 리간드가 있는 구조에서만 가능하다")
        workdir.mkdir(parents=True, exist_ok=True)
        atoms = structprep.parse_pdb(raw_pdb)
        ref = structprep.ligand_atoms(atoms, target.site.ligand, target.chain)
        ref_pdb = workdir / f"{target.site.ligand}_ref.pdb"
        ref_pdb.write_text(_atoms_to_pdb(ref), encoding="utf-8")

        ligand_in = _to_dockable(ref_pdb, workdir)
        out = workdir / f"{target.site.ligand}_redock.sdf"
        poses = self.dock(receptor=receptor, ligand=ligand_in, out=out, box=box, seed=self.config.seed)
        rmsd = _best_rmsd(ref_pdb, out)
        return {
            "engine": self.name,
            "ligand": target.site.ligand,
            "top_affinity": poses[0].affinity,
            "rmsd": rmsd,
            "n_poses": len(poses),
            "box": box,
            "seed": self.config.seed,
        }


def _atoms_to_pdb(atoms: list) -> str:
    lines = []
    for i, a in enumerate(atoms, start=1):
        lines.append(
            f"HETATM{i:5d} {a.name:<4s}{a.resname:>3s} {a.chain}{a.resseq:>4s}   "
            f"{a.x:8.3f}{a.y:8.3f}{a.z:8.3f}  1.00  0.00          {a.element:>2s}"
        )
    lines.append("END")
    return "\n".join(lines) + "\n"


def _to_dockable(pdb: Path, workdir: Path) -> Path:
    """리간드 PDB → SDF (결합차수·수소 복원). obabel 이 없으면 PDB 그대로 넘긴다."""
    obabel = shutil.which("obabel")
    if not obabel:
        log.warning("obabel 미설치 — 리간드 PDB 를 그대로 도킹한다 (결합차수 추정 정확도 저하)")
        return pdb
    out = workdir / (pdb.stem + ".sdf")
    subprocess.run([obabel, str(pdb), "-O", str(out), "-h"], capture_output=True, check=False)
    return out if out.exists() else pdb


def _best_rmsd(ref_pdb: Path, poses_file: Path) -> float:
    """대칭 보정된 RMSD. RDKit 가 있으면 GetBestRMS 를 쓴다."""
    from rdkit import Chem
    from rdkit.Chem import rdMolAlign

    ref = Chem.MolFromPDBFile(str(ref_pdb), removeHs=True, sanitize=False)
    supplier = (
        Chem.SDMolSupplier(str(poses_file), removeHs=True, sanitize=False)
        if poses_file.suffix == ".sdf"
        else [Chem.MolFromPDBFile(str(poses_file), removeHs=True, sanitize=False)]
    )
    best = float("inf")
    for probe in supplier:
        if probe is None:
            continue
        try:
            best = min(best, rdMolAlign.CalcRMS(probe, ref))
        except (RuntimeError, ValueError) as exc:
            log.debug("RMSD 계산 실패(원자 매칭): %s", exc)
    if best == float("inf"):
        raise RuntimeError("redock 포즈와 원본 리간드를 매칭하지 못했다")
    return round(best, 3)


def get_engine(config: Docking) -> DockingEngine:
    binary = shutil.which(config.engine)
    if not binary:
        raise EngineUnavailable(
            f"도킹 엔진 '{config.engine}' 을 PATH 에서 찾지 못했다.\n"
            "  conda install -c conda-forge smina   (또는 autodock-vina / gnina)\n"
            "엔진 없이도 모듈 3 의 화합물 준비와 모듈 4 의 물성·약물성 계산은 돌아간다."
        )
    return DockingEngine(binary=binary, config=config)


def engine_version(config: Docking) -> str | None:
    binary = shutil.which(config.engine)
    if not binary:
        return None
    res = subprocess.run([binary, "--version"], capture_output=True, text=True, check=False)
    return (res.stdout or res.stderr).strip().splitlines()[0] if (res.stdout or res.stderr) else None


def write_manifest(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
