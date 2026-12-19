"""경로 규약 한 곳. 모든 모듈은 여기를 통해서만 경로를 만든다 (기획안 10장).

철칙 두 가지:
  1. data/compounds/raw, data/targets/<PDB>/raw.pdb 는 어떤 코드도 덮어쓰지 않는다.
  2. 실행 산출물은 runs/<run_id>/ 아래에만 쓴다.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def project_root() -> Path:
    """INSILICO_ROOT 환경변수 > 저장소 루트(이 파일 기준) 순으로 결정."""
    env = os.environ.get("INSILICO_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[2]


# 쓰기 금지 영역 (write_guard 가 사용)
IMMUTABLE_DIRS = ("data/compounds/raw", "data/targets")
IMMUTABLE_NAMES = ("raw.pdb",)


@dataclass(frozen=True)
class Layout:
    root: Path

    # -------------------------------------------------- 입력 (불변 또는 준불변)
    @property
    def protocol_dir(self) -> Path:
        return self.root / "protocol"

    @property
    def raw_compounds(self) -> Path:
        return self.root / "data" / "compounds" / "raw"

    @property
    def prepared_compounds(self) -> Path:
        return self.root / "data" / "compounds" / "prepared"

    def target_dir(self, pdb: str) -> Path:
        return self.root / "data" / "targets" / pdb.upper()

    def raw_pdb(self, pdb: str) -> Path:
        return self.target_dir(pdb) / "raw.pdb"

    def receptor(self, pdb: str) -> Path:
        return self.target_dir(pdb) / "receptor.pdbqt"

    def box_json(self, pdb: str) -> Path:
        return self.target_dir(pdb) / "box.json"

    def redock_report(self, pdb: str) -> Path:
        return self.target_dir(pdb) / "redock_report.json"

    def decoy_dir(self, pdb: str) -> Path:
        return self.root / "data" / "decoys" / pdb.upper()

    # -------------------------------------------------- 실행 산출물
    def run_dir(self, run_id: str) -> Path:
        return self.root / "runs" / run_id

    def docking_dir(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "docking"

    def results_dir(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "results"

    def figures_dir(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "figures"

    def report_dir(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "report"

    def logs_dir(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "logs"

    @property
    def db(self) -> Path:
        return self.root / "platform.db"

    def ensure_run(self, run_id: str) -> Path:
        for d in (
            self.docking_dir(run_id),
            self.results_dir(run_id),
            self.figures_dir(run_id),
            self.report_dir(run_id),
            self.logs_dir(run_id),
        ):
            d.mkdir(parents=True, exist_ok=True)
        return self.run_dir(run_id)


def layout(root: str | Path | None = None) -> Layout:
    return Layout(Path(root).resolve() if root else project_root())


class ImmutableWriteError(RuntimeError):
    """불변 영역에 쓰려 했을 때."""


def write_guard(path: str | Path, root: str | Path | None = None) -> Path:
    """불변 영역 쓰기를 코드 레벨에서 막는다. 파일을 여는 모든 지점에서 호출한다."""
    p = Path(path).resolve()
    base = Path(root).resolve() if root else project_root()
    try:
        rel = p.relative_to(base).as_posix()
    except ValueError:
        return p  # 저장소 밖(테스트 tmpdir 등)은 통과
    if p.name in IMMUTABLE_NAMES:
        raise ImmutableWriteError(f"원본 파일은 덮어쓰지 않는다: {rel}")
    for guarded in IMMUTABLE_DIRS:
        if rel == guarded or rel.startswith(guarded + "/"):
            # data/targets 아래 파생 산출물은 허용, 원본 raw.pdb 만 금지
            if guarded == "data/targets":
                continue
            raise ImmutableWriteError(f"불변 영역이다. runs/<run_id>/ 아래에 써라: {rel}")
    return p
