"""화합물 준비 파이프라인 (기획안 5.2).

raw SMILES
  → 파싱 실패 격리 → salt/solvate 제거 → 중화 → InChIKey 중복 제거
  → 호변이성체·이온화 보정(pH) → 3D 좌표(ETKDGv3, seed 고정) → 최소화(MMFF94s→UFF)
  → PDBQT 변환(Meeko) → QC

화장품 전성분처럼 혼합물·추출물·폴리머가 섞인 라이브러리는 여기서 걸러
`non_dockable` 로 분류한다. 제외 건수는 보고서에 반드시 명시된다.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Descriptors, inchi
from rdkit.Chem.MolStandardize import rdMolStandardize

from common.schema import Prep

log = logging.getLogger("m3.ligprep")
RDLogger.DisableLog("rdApp.*")  # 파싱 경고는 우리가 직접 수집한다

# non_dockable 사유 코드 — 보고서 집계 키로 쓰이므로 문자열을 바꾸지 말 것
PARSE_FAILED = "parse_failed"
EMPTY_SMILES = "empty_smiles"
POLYMER = "polymer_or_undefined_repeat"
MIXTURE = "mixture_multiple_organic_fragments"
TOO_FLEXIBLE = "too_many_rotatable_bonds"
TOO_LARGE = "too_many_heavy_atoms"
NO_CARBON = "inorganic_no_carbon"
EMBED_FAILED = "embed_failed"
DUPLICATE = "duplicate_inchikey"

# salt/solvate 제거 후에도 남는 흔한 무기 조각
_SALT_REMOVER = rdMolStandardize.LargestFragmentChooser()
_UNCHARGER = rdMolStandardize.Uncharger()

_warned: set[str] = set()
# 실제로 적용된 조건이 설정과 다를 때 기록한다. 보고서가 설정값이 아니라 이 값을 인쇄한다.
FALLBACKS: dict[str, str] = {}


def _warn_once(key: str, msg: str, *args) -> None:
    """같은 경고를 화합물마다 반복해 로그를 덮지 않게 한다."""
    if key not in _warned:
        _warned.add(key)
        log.warning(msg, *args)


@dataclass
class LigandRecord:
    cmpd_id: str
    source_id: str
    smiles_raw: str
    smiles_clean: str | None = None
    inchikey: str | None = None
    dockable: bool = False
    reason: str | None = None
    representative_of: str | None = None
    mw: float | None = None
    heavy_atoms: int | None = None
    rotatable_bonds: int | None = None
    n_fragments: int | None = None
    structure_path: str | None = None
    structure_format: str | None = None

    def as_row(self) -> dict:
        return asdict(self)


@dataclass
class PrepSummary:
    total: int = 0
    dockable: int = 0
    non_dockable: int = 0
    duplicates_collapsed: int = 0
    reasons: dict[str, int] = field(default_factory=dict)
    fallbacks: dict[str, str] = field(default_factory=dict)

    def count(self, reason: str) -> None:
        self.reasons[reason] = self.reasons.get(reason, 0) + 1


def normalize_id(raw: str) -> str:
    """파일명으로 안전한 cmpd_id. 원본 ID는 source_id 에 그대로 보존된다."""
    out = []
    for ch in raw.strip():
        out.append(ch if (ch.isalnum() or ch in "-_") else "_")
    norm = "".join(out).strip("_")
    return norm[:96] or "unnamed"


def standardize(smiles: str, prep: Prep) -> tuple[Chem.Mol | None, str | None]:
    """단일 구조로 환원 가능한지 판정하고 표준화한다. 실패 사유는 두 번째 값으로 돌려준다."""
    if not smiles or not smiles.strip():
        return None, EMPTY_SMILES
    s = smiles.strip()
    if "*" in s:
        return None, POLYMER

    mol = Chem.MolFromSmiles(s)
    if mol is None:
        return None, PARSE_FAILED

    frags = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=False)
    organic = [f for f in frags if any(a.GetSymbol() == "C" for a in f.GetAtoms())]
    if len(organic) > 1:
        # 염/용매가 아니라 진짜 혼합물. 주성분 대리 지정은 사람이 판단한다 (기획안 13.1)
        sizes = sorted((f.GetNumHeavyAtoms() for f in organic), reverse=True)
        if len(sizes) > 1 and sizes[1] >= 6:
            return None, MIXTURE

    mol = _SALT_REMOVER.choose(mol)  # salt/solvate 제거 = 최대 fragment 선택
    try:
        Chem.SanitizeMol(mol)
    except (Chem.KekulizeException, ValueError):
        return None, PARSE_FAILED

    mol = _UNCHARGER.uncharge(mol)  # 중화
    try:
        Chem.SanitizeMol(mol)
    except (Chem.KekulizeException, ValueError):
        return None, PARSE_FAILED

    if not any(a.GetSymbol() == "C" for a in mol.GetAtoms()):
        return None, NO_CARBON
    if mol.GetNumHeavyAtoms() > prep.max_heavy_atoms:
        return None, TOO_LARGE
    if Descriptors.NumRotatableBonds(mol) > prep.max_rotatable_bonds:
        return None, TOO_FLEXIBLE
    return mol, None


def protonate(mol: Chem.Mol, prep: Prep) -> Chem.Mol:
    """pH 보정. Dimorphite-DL 이 있으면 쓰고, 없으면 RDKit 표준화로 물러선다.

    물러섰다는 사실은 호출부가 로그에 남긴다 — 조용히 다른 조건으로 계산하면 안 된다.
    """
    if prep.tautomer == "none":
        return mol
    if prep.tautomer == "dimorphite":
        try:
            from dimorphite_dl import protonate_smiles  # type: ignore
        except ImportError:
            FALLBACKS["protonation"] = (
                f"Dimorphite-DL 미설치 — pH {prep.ph} 이온화 보정 미적용, "
                "RDKit 정규 호변이성체만 적용됨"
            )
            _warn_once(
                "dimorphite",
                "Dimorphite-DL 미설치 — pH %.1f 이온화 보정을 건너뛰고 RDKit 정규 호변이성체만 적용한다. "
                "결과 파일에는 이 조건이 그대로 기록된다",
                prep.ph,
            )
        else:
            variants = protonate_smiles(
                Chem.MolToSmiles(mol), ph_min=prep.ph - 0.5, ph_max=prep.ph + 0.5
            )
            if variants:
                cand = Chem.MolFromSmiles(variants[0])
                if cand is not None:
                    return cand
    enumerator = rdMolStandardize.TautomerEnumerator()
    return enumerator.Canonicalize(mol)


def embed_3d(mol: Chem.Mol, prep: Prep) -> tuple[Chem.Mol | None, str]:
    """ETKDGv3 + 최소화. seed 고정이므로 같은 입력은 같은 좌표를 낸다."""
    molh = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = prep.embed_seed
    params.useSmallRingTorsions = True
    if AllChem.EmbedMolecule(molh, params) != 0:
        params.useRandomCoords = True
        if AllChem.EmbedMolecule(molh, params) != 0:
            return None, "embed"
    ff_used = "none"
    if prep.forcefield.startswith("MMFF") and AllChem.MMFFHasAllMoleculeParams(molh):
        variant = "MMFF94s" if prep.forcefield == "MMFF94s" else "MMFF94"
        if AllChem.MMFFOptimizeMolecule(molh, mmffVariant=variant, maxIters=2000) == 0:
            ff_used = variant
    if ff_used == "none":
        if AllChem.UFFOptimizeMolecule(molh, maxIters=2000) == 0:
            ff_used = "UFF"
        else:
            ff_used = "unconverged"
    return molh, ff_used


def write_structure(mol: Chem.Mol, out_dir: Path, cmpd_id: str) -> tuple[Path, str]:
    """Meeko 가 있으면 PDBQT, 없으면 SDF. 어느 쪽인지는 ligand_qc.csv 에 기록된다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        from meeko import MoleculePreparation, PDBQTWriterLegacy  # type: ignore
    except ImportError:
        path = out_dir / f"{cmpd_id}.sdf"
        writer = Chem.SDWriter(str(path))
        writer.write(mol)
        writer.close()
        return path, "sdf"

    prep = MoleculePreparation()
    setups = prep.prepare(mol)
    pdbqt, ok, err = PDBQTWriterLegacy.write_string(setups[0])
    if not ok:
        raise RuntimeError(f"Meeko PDBQT 변환 실패: {err}")
    path = out_dir / f"{cmpd_id}.pdbqt"
    path.write_text(pdbqt, encoding="utf-8")
    return path, "pdbqt"


def prepare_library(
    rows: list[tuple[str, str]],
    prep: Prep,
    out_dir: Path,
    *,
    write_3d: bool = True,
) -> tuple[list[LigandRecord], PrepSummary]:
    """(source_id, smiles) 목록을 받아 전건 판정 결과를 돌려준다.

    원 ID는 모두 보존하고, InChIKey 가 같은 것은 대표 1건만 계산한다.
    """
    FALLBACKS.clear()
    summary = PrepSummary(total=len(rows))
    records: list[LigandRecord] = []
    seen: dict[str, str] = {}  # inchikey -> 대표 cmpd_id
    used_ids: set[str] = set()

    for source_id, smiles in rows:
        cmpd_id = normalize_id(source_id)
        suffix = 2
        while cmpd_id in used_ids:
            cmpd_id = f"{normalize_id(source_id)}_{suffix}"
            suffix += 1
        used_ids.add(cmpd_id)

        rec = LigandRecord(cmpd_id=cmpd_id, source_id=source_id, smiles_raw=smiles or "")
        mol, reason = standardize(smiles or "", prep)
        if mol is None:
            rec.reason = reason
            summary.non_dockable += 1
            summary.count(reason or "unknown")
            records.append(rec)
            continue

        rec.n_fragments = len(Chem.GetMolFrags(mol))
        mol = protonate(mol, prep)
        rec.smiles_clean = Chem.MolToSmiles(mol)
        rec.inchikey = inchi.MolToInchiKey(mol) or None
        rec.mw = round(Descriptors.MolWt(mol), 3)
        rec.heavy_atoms = mol.GetNumHeavyAtoms()
        rec.rotatable_bonds = Descriptors.NumRotatableBonds(mol)

        if rec.inchikey and rec.inchikey in seen:
            rec.reason = DUPLICATE
            rec.representative_of = seen[rec.inchikey]
            summary.duplicates_collapsed += 1
            summary.count(DUPLICATE)
            records.append(rec)
            continue
        if rec.inchikey:
            seen[rec.inchikey] = cmpd_id

        if write_3d:
            mol3d, ff = embed_3d(mol, prep)
            if mol3d is None:
                rec.reason = EMBED_FAILED
                summary.non_dockable += 1
                summary.count(EMBED_FAILED)
                records.append(rec)
                continue
            path, fmt = write_structure(mol3d, out_dir, cmpd_id)
            rec.structure_path = str(path)
            rec.structure_format = fmt
            log.debug("%s 3D 생성 (%s, %s)", cmpd_id, fmt, ff)

        rec.dockable = True
        summary.dockable += 1
        records.append(rec)

    summary.fallbacks = dict(FALLBACKS)
    structure_formats = {r.structure_format for r in records if r.structure_format}
    if structure_formats == {"sdf"}:
        summary.fallbacks["ligand_format"] = "Meeko 미설치 — PDBQT 대신 SDF 로 출력됨"
    return records, summary
