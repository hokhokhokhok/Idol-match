"""protocol.yaml 스키마 (기획안 3.1).

이 파일이 플랫폼의 단일 진실 원천이다. 여섯 모듈은 모두 Protocol 객체만 읽는다.
스키마를 바꾸면 반드시 tests/test_m1_protocol.py 를 같이 고친다.
"""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    """오타난 키를 조용히 무시하지 않는다. 설정 오타는 재현성을 깨는 가장 흔한 원인."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- targets


class SiteMode(str, Enum):
    COCRYSTAL_LIGAND = "cocrystal_ligand"  # 공결정 리간드 중심 ± padding
    RESIDUES = "residues"  # 잔기 목록의 질량중심
    EXPLICIT = "explicit"  # 좌표 직접 지정
    FPOCKET = "fpocket"  # fpocket 상위 포켓


class Site(StrictModel):
    mode: SiteMode
    ligand: str | None = Field(
        default=None, description="HET code. mode=cocrystal_ligand 일 때 필수 (예: TES)"
    )
    residues: list[str] | None = Field(
        default=None, description="예: ['A:705', 'A:741']. mode=residues 일 때 필수"
    )
    center: tuple[float, float, float] | None = None
    pocket_rank: int = Field(default=1, ge=1, description="mode=fpocket 일 때 사용할 포켓 순위")

    @model_validator(mode="after")
    def _mode_requirements(self) -> "Site":
        if self.mode is SiteMode.COCRYSTAL_LIGAND and not self.ligand:
            raise ValueError("site.mode=cocrystal_ligand 에는 site.ligand (HET code)가 필요하다")
        if self.mode is SiteMode.RESIDUES and not self.residues:
            raise ValueError("site.mode=residues 에는 site.residues 가 필요하다")
        if self.mode is SiteMode.EXPLICIT and self.center is None:
            raise ValueError("site.mode=explicit 에는 site.center 가 필요하다")
        return self


class Target(StrictModel):
    uniprot: Annotated[str, Field(pattern=r"^[A-Z0-9]{6,10}$")]
    pdb: Annotated[str, Field(pattern=r"^[0-9][A-Za-z0-9]{3}$")]
    label: str | None = Field(default=None, description="보고서에 찍힐 사람용 이름 (예: 'AR LBD')")
    site: Site
    redock_rmsd_max: float = Field(default=2.0, gt=0, le=5.0)
    keep_hetatms: list[str] = Field(
        default_factory=list,
        description="보존할 기능적 금속·보조인자 HET code (예: ['ZN', 'HEM', 'NAP'])",
    )
    chain: str | None = Field(default=None, description="사용할 체인. None이면 첫 체인")

    @field_validator("pdb")
    @classmethod
    def _upper_pdb(cls, v: str) -> str:
        return v.upper()


# --------------------------------------------------------------------------- library


class Library(StrictModel):
    source: Path
    id_column: str = "ingredient_name"
    smiles_column: str = "smiles"
    encoding: str = "utf-8"


# --------------------------------------------------------------------------- prep


class Prep(StrictModel):
    ph: float = Field(default=7.4, ge=0, le=14)
    tautomer: Literal["dimorphite", "rdkit", "none"] = "dimorphite"
    conformers: int = Field(default=1, ge=1, le=50)
    max_rotatable_bonds: int = Field(default=10, ge=0)
    max_heavy_atoms: int = Field(default=100, ge=1)
    forcefield: Literal["MMFF94s", "MMFF94", "UFF"] = "MMFF94s"
    embed_seed: int = Field(default=0xF00D, description="ETKDGv3 seed. 0이면 비결정적 — 금지")

    @field_validator("embed_seed")
    @classmethod
    def _nonzero_seed(cls, v: int) -> int:
        if v == 0:
            raise ValueError("embed_seed=0 은 RDKit에서 비결정적이다. 양수 seed를 지정하라")
        return v


# --------------------------------------------------------------------------- docking


class Box(StrictModel):
    padding: float = Field(default=8.0, gt=0, le=20)
    size: tuple[float, float, float] | None = Field(
        default=None, description="지정하면 padding 대신 고정 박스 크기 사용"
    )


class Docking(StrictModel):
    engine: Literal["smina", "vina", "gnina"] = "smina"
    scoring: Literal["default", "vinardo", "ad4_scoring"] = "default"
    exhaustiveness: int = Field(default=16, ge=1, le=256)
    num_modes: int = Field(default=9, ge=1, le=50)
    seed: int = Field(default=20271201, description="재현성 고정 seed")
    replicates: int = Field(
        default=3, ge=1, le=10, description="seed를 바꿔 반복. 편차로 순위 신뢰도를 판정한다"
    )
    unstable_sd_kcal: float = Field(
        default=0.5, gt=0, description="반복 간 표준편차가 이 값을 넘으면 unstable 플래그"
    )
    cpu_per_job: int = Field(default=1, ge=1)
    box: Box = Field(default_factory=Box)

    @property
    def replicate_seeds(self) -> list[int]:
        """재현 가능한 방식으로 파생시킨 반복 seed. 난수로 뽑지 않는다."""
        return [self.seed + 1000 * i for i in range(self.replicates)]


# --------------------------------------------------------------------------- admet


class Admet(StrictModel):
    predictors: list[str] = Field(default_factory=lambda: ["rdkit_physchem"])
    rules: list[Literal["lipinski", "veber", "pains", "brenk", "nih", "zinc"]] = Field(
        default_factory=lambda: ["lipinski", "veber", "pains", "brenk"]
    )
    ad_similarity_min: float = Field(
        default=0.3,
        ge=0,
        le=1,
        description="적용도메인 판정: 학습셋 최근접 Tanimoto 평균이 이 값 미만이면 low_confidence",
    )
    allow_external_upload: bool = Field(
        default=False,
        description="사내 미출원 물질 구조의 외부 예측 서버 전송 허용 여부. 기본 금지 (기획안 9.2)",
    )


# --------------------------------------------------------------------------- scoring


class Weights(StrictModel):
    affinity: float = Field(default=0.45, ge=0, le=1)
    admet: float = Field(default=0.30, ge=0, le=1)
    druglike: float = Field(default=0.15, ge=0, le=1)
    novelty: float = Field(default=0.10, ge=0, le=1)

    @model_validator(mode="after")
    def _sum_to_one(self) -> "Weights":
        total = self.affinity + self.admet + self.druglike + self.novelty
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"scoring.weights 합이 1.0이어야 한다 (현재 {total:.4f})")
        return self


class Scoring(StrictModel):
    weights: Weights = Field(default_factory=Weights)
    flags_block: list[str] = Field(
        default_factory=lambda: ["pains_hit", "ames_positive", "herg_high"],
        description="하나라도 있으면 순위에서 별도 구간으로 강등 (탈락이 아니라 강등)",
    )
    normalize: Literal["decoy_z", "library_z"] = Field(
        default="decoy_z", description="타겟 간 점수 정규화 기준. 디코이가 없으면 library_z로 자동 하향"
    )
    confidence_floor: float = Field(default=0.6, ge=0, le=1)


# --------------------------------------------------------------------------- validation


class Validation(StrictModel):
    redock_warn_rmsd: float = Field(default=2.0, gt=0)
    redock_fail_rmsd: float = Field(default=3.0, gt=0)
    decoys_per_target: int = Field(default=0, ge=0, description="0이면 디코이 비활성")
    ef1_min: float = Field(default=5.0, ge=0, description="L2 합격 기준 EF1%")
    auc_min: float = Field(default=0.7, ge=0, le=1)
    spearman_min: float = Field(default=0.4, description="L3 스파이크인 순위 상관 합격 기준")

    @model_validator(mode="after")
    def _warn_lt_fail(self) -> "Validation":
        if self.redock_warn_rmsd >= self.redock_fail_rmsd:
            raise ValueError("redock_warn_rmsd < redock_fail_rmsd 여야 한다")
        return self


# --------------------------------------------------------------------------- project


class Project(StrictModel):
    id: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9\-]{2,31}$")]
    objective: str = Field(min_length=5)
    owner: str = Field(min_length=1)


class Protocol(StrictModel):
    """protocol.yaml 전체."""

    project: Project
    targets: list[Target] = Field(
        default_factory=list, description="모듈 2 리뷰 게이트 통과 후 채워진다. 비어 있어도 유효"
    )
    library: Library
    prep: Prep = Field(default_factory=Prep)
    docking: Docking = Field(default_factory=Docking)
    admet: Admet = Field(default_factory=Admet)
    scoring: Scoring = Field(default_factory=Scoring)
    validation: Validation = Field(default_factory=Validation)

    @model_validator(mode="after")
    def _unique_targets(self) -> "Protocol":
        keys = [(t.uniprot, t.pdb) for t in self.targets]
        dupes = {k for k in keys if keys.count(k) > 1}
        if dupes:
            raise ValueError(f"targets 에 중복이 있다: {sorted(dupes)}")
        return self

    # ------------------------------------------------------------------ helpers

    @classmethod
    def load(cls, path: str | Path) -> "Protocol":
        path = Path(path)
        with path.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        if not isinstance(raw, dict):
            raise ValueError(f"{path} 최상위가 매핑이 아니다")
        return cls.model_validate(raw)

    def canonical_json(self) -> str:
        """해시 계산용 정규화 표현. 키 순서·공백에 흔들리지 않는다."""
        return json.dumps(
            self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )

    @property
    def protocol_sha(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    @property
    def config_hash(self) -> str:
        """run_id 에 들어갈 짧은 해시."""
        return self.protocol_sha[:8]

    def target(self, pdb: str) -> Target:
        for t in self.targets:
            if t.pdb == pdb.upper():
                return t
        raise KeyError(f"protocol.targets 에 PDB {pdb} 가 없다")
