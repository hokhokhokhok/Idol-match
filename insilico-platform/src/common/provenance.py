"""run_id 생성과 추적성 메타데이터 (기획안 3.3, 8.1).

run_id = <프로젝트ID>_<날짜>_<설정해시8>
이후 모든 파일과 DB 레코드에 이 키가 붙는다.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from datetime import date
from pathlib import Path

from .schema import Protocol


def make_run_id(protocol: Protocol, on: date | None = None) -> str:
    stamp = (on or date.today()).strftime("%Y%m%d")
    return f"{protocol.project.id}_{stamp}_{protocol.config_hash}"


def sha256_file(path: str | Path, *, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def sha256_files(paths: list[Path]) -> str:
    """입력 파일 집합의 결합 해시. 경로 기준으로 정렬해 순서에 흔들리지 않게 한다."""
    h = hashlib.sha256()
    for p in sorted(paths, key=lambda x: str(x)):
        if p.is_file():
            h.update(p.name.encode("utf-8"))
            h.update(sha256_file(p).encode("ascii"))
    return h.hexdigest()


def git_commit(root: str | Path | None = None) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(root) if root else None,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    commit = out.stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(root) if root else None,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    ).stdout.strip()
    return f"{commit}{'-dirty' if dirty else ''}"


def env_lock_hash(root: str | Path) -> str | None:
    """conda-lock.yml 이 있으면 그 해시, 없으면 environment.yml 해시."""
    root = Path(root)
    for name in ("conda-lock.yml", "environment.yml"):
        p = root / name
        if p.is_file():
            return f"{name}:{sha256_file(p)[:16]}"
    return None


def collect(protocol: Protocol, root: str | Path, inputs: list[Path] | None = None) -> dict:
    """runs 테이블에 그대로 넣을 수 있는 메타데이터 묶음."""
    root = Path(root)
    return {
        "protocol_sha": protocol.protocol_sha,
        "code_commit": git_commit(root) or os.environ.get("INSILICO_COMMIT"),
        "env_lock": env_lock_hash(root),
        "inputs_sha": sha256_files(inputs or []) if inputs else None,
    }
