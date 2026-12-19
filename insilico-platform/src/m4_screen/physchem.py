"""물리화학적 특성·약물성 프로파일링과 피부 경로 지표 (기획안 6.1, 6.2).

규칙 필터는 **탈락이 아니라 플래그**로 남긴다. 전신 약물 기준으로 제외된 항목이
국소 제형에서는 유망한 경우가 많기 때문이다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors, QED, rdMolDescriptors
from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams

log = logging.getLogger("m4.physchem")

_CATALOG_IDS = {
    "pains": FilterCatalogParams.FilterCatalogs.PAINS,
    "brenk": FilterCatalogParams.FilterCatalogs.BRENK,
    "nih": FilterCatalogParams.FilterCatalogs.NIH,
    "zinc": FilterCatalogParams.FilterCatalogs.ZINC,
}
_catalog_cache: dict[str, FilterCatalog] = {}


def _catalog(name: str) -> FilterCatalog:
    if name not in _catalog_cache:
        params = FilterCatalogParams()
        params.AddCatalog(_CATALOG_IDS[name])
        _catalog_cache[name] = FilterCatalog(params)
    return _catalog_cache[name]


@dataclass
class Profile:
    cmpd_id: str
    descriptors: dict[str, float] = field(default_factory=dict)
    rules: dict[str, bool] = field(default_factory=dict)  # True = 위반/적중
    flags: list[str] = field(default_factory=list)
    alerts: dict[str, list[str]] = field(default_factory=dict)  # 카탈로그별 적중 이름


def descriptors(mol: Chem.Mol) -> dict[str, float]:
    """RDKit 으로 바로 계산 가능한 물성 (기획안 6.1)."""
    mw = Descriptors.MolWt(mol)
    logp = Crippen.MolLogP(mol)
    d = {
        "mw": mw,
        "clogp": logp,
        "tpsa": rdMolDescriptors.CalcTPSA(mol),
        "hbd": rdMolDescriptors.CalcNumHBD(mol),
        "hba": rdMolDescriptors.CalcNumHBA(mol),
        "rotatable_bonds": rdMolDescriptors.CalcNumRotatableBonds(mol),
        "aromatic_rings": rdMolDescriptors.CalcNumAromaticRings(mol),
        "rings": rdMolDescriptors.CalcNumRings(mol),
        "fsp3": rdMolDescriptors.CalcFractionCSP3(mol),
        "heavy_atoms": float(mol.GetNumHeavyAtoms()),
        "qed": QED.qed(mol),
        "formal_charge": float(Chem.GetFormalCharge(mol)),
        "mr": Crippen.MolMR(mol),
    }
    d["log_kp"] = potts_guy_logkp(mw, logp)
    return {k: round(float(v), 4) for k, v in d.items()}


def potts_guy_logkp(mw: float, logp: float) -> float:
    """경피흡수 계수 log Kp (cm/s), Potts-Guy 식.

        log Kp = -2.7 + 0.71·logP − 0.0061·MW

    국소 제형에서는 경구 생체이용률보다 이 지표가 의사결정을 가른다 (기획안 6.2).
    회귀식 적용범위(MW < 500, -1 < logP < 5) 밖은 호출부에서 low_confidence 로 표시한다.
    """
    return -2.7 + 0.71 * logp - 0.0061 * mw


def logkp_in_domain(mw: float, logp: float) -> bool:
    return mw < 500 and -1.0 <= logp <= 5.0


def rule_violations(d: dict[str, float]) -> dict[str, bool]:
    """규칙별 위반 여부. True 가 '걸렸다'."""
    lipinski = sum(
        [d["mw"] > 500, d["clogp"] > 5, d["hbd"] > 5, d["hba"] > 10]
    )
    return {
        "lipinski": lipinski >= 2,  # 1개 위반까지는 관용 (통상 관행)
        "lipinski_violations": float(lipinski),  # type: ignore[dict-item]
        "veber": d["rotatable_bonds"] > 10 or d["tpsa"] > 140,
        "ghose": not (160 <= d["mw"] <= 480 and -0.4 <= d["clogp"] <= 5.6 and 20 <= d["heavy_atoms"] <= 70),
        "lead_like": not (d["mw"] <= 350 and d["clogp"] <= 3.5),
    }


def structural_alerts(mol: Chem.Mol, catalogs: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for name in catalogs:
        if name not in _CATALOG_IDS:
            continue
        matches = _catalog(name).GetMatches(mol)
        if matches:
            hits[name] = sorted({m.GetDescription() for m in matches})
    return hits


def profile(cmpd_id: str, mol: Chem.Mol, rules: list[str]) -> Profile:
    d = descriptors(mol)
    prof = Profile(cmpd_id=cmpd_id, descriptors=d)

    viol = rule_violations(d)
    catalog_names = [r for r in rules if r in _CATALOG_IDS]
    prof.alerts = structural_alerts(mol, catalog_names)

    prof.rules = {k: bool(v) for k, v in viol.items() if isinstance(v, bool)}
    prof.rules |= {name: True for name in prof.alerts}

    if "lipinski" in rules and viol["lipinski"]:
        prof.flags.append("lipinski_fail")
    if "veber" in rules and viol["veber"]:
        prof.flags.append("veber_fail")
    if "pains" in prof.alerts:
        prof.flags.append("pains_hit")
    if "brenk" in prof.alerts:
        prof.flags.append("brenk_hit")
    if not logkp_in_domain(d["mw"], d["clogp"]):
        prof.flags.append("logkp_out_of_domain")
    if d["mw"] > 500:
        prof.flags.append("mw_gt_500_poor_skin_permeation")
    return prof


def druglike_score(d: dict[str, float]) -> float:
    """0~1. QED 를 주축으로 하되 국소 적용을 염두에 둔 보정을 더한다."""
    score = 0.7 * d["qed"]
    # 각질층 투과에 유리한 구간(MW 150~500, logP 1~3.5)에 가점
    if 150 <= d["mw"] <= 500:
        score += 0.15
    if 1.0 <= d["clogp"] <= 3.5:
        score += 0.15
    return round(min(score, 1.0), 4)


def admet_proxy_score(d: dict[str, float], flags: list[str]) -> tuple[float, str]:
    """외부 예측 서비스를 쓰지 않을 때의 **국소 적용 대리 점수**와 신뢰도 라벨.

    실제 ADMET 다중 지표(CYP, hERG, Ames, 감작성)는 전용 예측기가 붙어야 하며,
    그때까지 이 값은 반드시 low_confidence 로 보고된다. 숫자를 주되 출처를 속이지 않는다.
    """
    kp = d["log_kp"]
    # 경피흡수: log Kp -4 ~ -1 구간을 선호 (너무 낮으면 흡수 안 되고 너무 높으면 전신 노출)
    kp_term = max(0.0, 1.0 - abs(kp + 2.5) / 2.5)
    tpsa_term = 1.0 if 20 <= d["tpsa"] <= 90 else max(0.0, 1.0 - abs(d["tpsa"] - 55) / 120)
    penalty = 0.2 * len([f for f in flags if f.endswith(("_hit", "_fail"))])
    score = max(0.0, min(1.0, 0.5 * kp_term + 0.5 * tpsa_term - penalty))
    return round(score, 4), "low_confidence"
