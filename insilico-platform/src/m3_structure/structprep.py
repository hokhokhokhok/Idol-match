"""단백질 준비·결합부위 정의 (기획안 5.1).

박스 계산(공결정 리간드 중심 ± padding)은 외부 의존성 없이 PDB 를 직접 읽어 처리한다.
정리·결측 보완·양성자화는 PDBFixer/OpenMM/PROPKA3 가 있어야 하며, 없으면
MissingDependency 로 즉시 멈춘다 — 조용히 다른 조건으로 구조를 만들지 않는다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from common.schema import Box, Site, SiteMode, Target

log = logging.getLogger("m3.structprep")

# 결정화 첨가물 등 기본 제거 대상. 기능적 금속·보조인자는 target.keep_hetatms 로 보존한다.
DEFAULT_STRIP = {
    "HOH", "DOD", "SO4", "PO4", "GOL", "EDO", "PEG", "PG4", "MPD", "DMS", "ACT",
    "TRS", "MES", "EPE", "IMD", "FMT", "CIT", "TLA", "NO3", "CL", "BR", "IOD", "NA", "K",
}


class MissingDependency(RuntimeError):
    """계산에 필요한 패키지가 없다. 대체 경로로 몰래 넘어가지 않기 위한 예외."""


@dataclass(frozen=True)
class Atom:
    record: str
    serial: int
    name: str
    resname: str
    chain: str
    resseq: str
    x: float
    y: float
    z: float
    element: str

    @property
    def is_hetatm(self) -> bool:
        return self.record == "HETATM"


def parse_pdb(path: str | Path) -> list[Atom]:
    """ATOM/HETATM 레코드만 고정폭으로 읽는다. 좌표만 쓰므로 가벼운 파서로 충분하다."""
    atoms: list[Atom] = []
    with Path(path).open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.startswith(("ATOM  ", "HETATM")):
                continue
            try:
                atoms.append(
                    Atom(
                        record=line[0:6].strip(),
                        serial=int(line[6:11]),
                        name=line[12:16].strip(),
                        resname=line[17:20].strip(),
                        chain=line[21].strip() or "A",
                        resseq=line[22:27].strip(),
                        x=float(line[30:38]),
                        y=float(line[38:46]),
                        z=float(line[46:54]),
                        element=(line[76:78].strip() or line[12:16].strip()[:1]).upper(),
                    )
                )
            except ValueError:
                log.debug("좌표 파싱 실패, 건너뜀: %s", line.rstrip())
    return atoms


def ligand_atoms(atoms: list[Atom], het_code: str, chain: str | None = None) -> list[Atom]:
    code = het_code.strip().upper()
    hits = [a for a in atoms if a.is_hetatm and a.resname.upper() == code]
    if chain:
        chain_hits = [a for a in hits if a.chain == chain]
        if chain_hits:
            hits = chain_hits
    if not hits:
        present = sorted({a.resname for a in atoms if a.is_hetatm and a.resname not in DEFAULT_STRIP})
        raise ValueError(f"HET code {code} 가 구조에 없다. 구조에 있는 후보: {present}")
    # 같은 코드가 여러 사본이면 첫 잔기 하나만 쓴다 (사본별 박스가 달라지는 사고 방지)
    first = (hits[0].chain, hits[0].resseq)
    return [a for a in hits if (a.chain, a.resseq) == first]


def residue_atoms(atoms: list[Atom], residues: list[str]) -> list[Atom]:
    wanted = set()
    for spec in residues:
        chain, _, seq = spec.partition(":")
        wanted.add((chain.strip() or "A", seq.strip()))
    hits = [a for a in atoms if (a.chain, a.resseq) in wanted]
    if not hits:
        raise ValueError(f"지정한 잔기를 찾지 못했다: {residues}")
    return hits


def _extent(sel: list[Atom]) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    xs = [a.x for a in sel]
    ys = [a.y for a in sel]
    zs = [a.z for a in sel]
    center = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2)
    span = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    return center, span


def compute_box(atoms: list[Atom], site: Site, box: Box, *, chain: str | None = None) -> dict:
    """결합부위 박스. 공결정 리간드 중심 ± padding 이 기본 (기획안 5.1)."""
    if site.mode is SiteMode.EXPLICIT:
        assert site.center is not None
        center, span = tuple(site.center), (0.0, 0.0, 0.0)
        basis = "explicit"
    elif site.mode is SiteMode.COCRYSTAL_LIGAND:
        sel = ligand_atoms(atoms, site.ligand or "", chain)
        center, span = _extent(sel)
        basis = f"cocrystal_ligand:{site.ligand}({len(sel)} atoms)"
    elif site.mode is SiteMode.RESIDUES:
        sel = residue_atoms(atoms, site.residues or [])
        center, span = _extent(sel)
        basis = f"residues:{','.join(site.residues or [])}"
    else:  # FPOCKET
        raise MissingDependency(
            "site.mode=fpocket 은 fpocket 설치가 필요하다 (conda install -c conda-forge fpocket)"
        )

    size = box.size or tuple(round(s + 2 * box.padding, 3) for s in span)
    return {
        "center": [round(c, 3) for c in center],
        "size": [round(s, 3) for s in size],
        "padding": box.padding,
        "basis": basis,
        "ligand_span": [round(s, 3) for s in span],
    }


def strip_hetatms(atoms: list[Atom], keep: list[str]) -> tuple[list[Atom], dict[str, int]]:
    """물·이온·결정화 첨가물 제거. keep 에 든 기능적 금속·보조인자는 보존한다."""
    keep_set = {k.upper() for k in keep}
    kept: list[Atom] = []
    removed: dict[str, int] = {}
    for a in atoms:
        if a.is_hetatm and a.resname.upper() in DEFAULT_STRIP and a.resname.upper() not in keep_set:
            removed[a.resname.upper()] = removed.get(a.resname.upper(), 0) + 1
            continue
        kept.append(a)
    return kept, removed


def heavy_atom_rmsd(ref: list[Atom], probe: list[Atom]) -> float:
    """원자 순서가 같다고 가정한 중원자 RMSD (redocking 판정용).

    대칭 보정이 필요한 리간드는 RDKit GetBestRMS 로 재계산해야 한다. 그 경로는
    redock 커맨드에서 RDKit 가 가능한 경우 우선 사용한다.
    """
    r = [a for a in ref if a.element != "H"]
    p = [a for a in probe if a.element != "H"]
    if len(r) != len(p) or not r:
        raise ValueError(f"원자 수 불일치: ref {len(r)} vs probe {len(p)}")
    total = sum((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 for a, b in zip(r, p))
    return (total / len(r)) ** 0.5


def redock_verdict(rmsd: float, target: Target, warn: float, fail: float) -> str:
    """RMSD ≤ 2.0 통과 / 2.0~3.0 경고 / 3.0 초과 실패 (기획안 5.1)."""
    if rmsd <= min(target.redock_rmsd_max, warn):
        return "pass"
    if rmsd <= fail:
        return "warn"
    return "fail"
