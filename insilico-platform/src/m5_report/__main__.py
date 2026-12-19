"""모듈 5 — 통합 해석·우선순위·리포트 (기획안 7장).

  python -m m5_report score   --protocol P.yaml
  python -m m5_report report  --protocol P.yaml
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from common import db
from common.cli import add_common_args, arg_config, build_dispatcher, load_protocol, resolve_run_id, write_json
from common.paths import write_guard

from . import scoring

log = logging.getLogger("m5")


def _load_admet(conn, run_id: str) -> dict[str, dict]:
    out: dict[str, dict] = defaultdict(dict)
    for r in db.fetch(
        conn,
        "SELECT cmpd_id, endpoint, value, value_text, confidence FROM admet WHERE run_id = ?",
        (run_id,),
    ):
        out[r["cmpd_id"]][r["endpoint"]] = {
            "value": r["value"], "text": r["value_text"], "confidence": r["confidence"]
        }
    return out


def _load_best_affinity(conn, run_id: str) -> dict[tuple[str, str], float]:
    """(target, cmpd) → 반복 평균의 최상위 포즈 점수."""
    rows = db.fetch(
        conn,
        "SELECT target, cmpd_id, AVG(affinity) AS a FROM docking "
        "WHERE run_id = ? AND pose = 1 GROUP BY target, cmpd_id",
        (run_id,),
    )
    return {(r["target"], r["cmpd_id"]): r["a"] for r in rows}


def _verified_targets(conn, run_id: str) -> set[str]:
    rows = db.fetch(conn, "SELECT pdb_id, verified FROM targets WHERE run_id = ?", (run_id,))
    return {r["pdb_id"] for r in rows if r["verified"]}


def _novelty(smiles_by_id: dict[str, str], reference: Path | None) -> tuple[dict[str, float], bool]:
    """참조 집합 대비 최대 Tanimoto 의 보수(1-sim). 참조가 없으면 중립 0.5 + 미평가 표기."""
    if not reference or not reference.exists():
        return {k: 0.5 for k in smiles_by_id}, False
    from rdkit import Chem, DataStructs
    from rdkit.Chem import rdFingerprintGenerator

    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    refs = []
    for line in reference.read_text(encoding="utf-8").splitlines():
        s = line.split()[0] if line.strip() else ""
        m = Chem.MolFromSmiles(s) if s else None
        if m is not None:
            refs.append(gen.GetFingerprint(m))
    out = {}
    for cmpd_id, smi in smiles_by_id.items():
        m = Chem.MolFromSmiles(smi)
        if m is None or not refs:
            out[cmpd_id] = 0.5
            continue
        fp = gen.GetFingerprint(m)
        out[cmpd_id] = round(1.0 - max(DataStructs.BulkTanimotoSimilarity(fp, refs)), 4)
    return out, True


def _score_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--aggregate", choices=["mean", "max"], default="mean",
                   help="다중 타겟 z 합산 방식. mean=범용 억제, max=단일 타겟 특이")
    p.add_argument("--reference-smi", type=Path, default=None, help="novelty 계산용 참조 SMILES")
    p.add_argument("--allow-unverified", action="store_true",
                   help="redock 미검증 타겟의 점수도 순위에 포함 (기본 금지)")


@arg_config(_score_args)
def score(args: argparse.Namespace) -> int:
    """타겟별 정규화 → LE → 종합 우선순위. 미검증 타겟은 기본적으로 순위에서 제외한다."""
    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    lay.ensure_run(run_id)

    with db.connect(lay.db) as conn:
        best = _load_best_affinity(conn, run_id)
        admet = _load_admet(conn, run_id)
        verified = _verified_targets(conn, run_id)
        cmpds = {
            r["cmpd_id"]: r["smiles_clean"]
            for r in db.fetch(
                conn,
                "SELECT cmpd_id, smiles_clean FROM compounds WHERE run_id = ? AND smiles_clean IS NOT NULL",
                (run_id,),
            )
        }

        if not admet:
            log.error("run %s 에 물성 프로파일이 없다. m4_screen profile 을 먼저 돌려라", run_id)
            return 1

        excluded: set[str] = set()
        if best and not args.allow_unverified:
            all_targets = {t for t, _ in best}
            excluded = all_targets - verified
            if excluded:
                log.warning("구조 미검증 타겟 %s 의 점수는 순위에 쓰지 않는다 (--allow-unverified 로 강제 가능)",
                            sorted(excluded))

        aff_by_target: dict[str, list[float]] = defaultdict(list)
        for (target, _), a in best.items():
            if target not in excluded:
                aff_by_target[target].append(a)

        decoys = _load_decoys(lay, aff_by_target)
        stats = scoring.target_stats(aff_by_target, decoys, protocol.scoring.normalize)

        novelty, novelty_assessed = _novelty(cmpds, args.reference_smi)

        results = []
        for cmpd_id in sorted(cmpds):
            endpoints = admet.get(cmpd_id, {})
            if not endpoints:
                continue
            per_target_z, les = {}, []
            for target, st in stats.items():
                a = best.get((target, cmpd_id))
                if a is None:
                    continue
                per_target_z[target] = st.z(a)
                ha = int((endpoints.get("heavy_atoms") or {}).get("value") or 0)
                le = scoring.ligand_efficiency(a, ha)
                if le is not None:
                    les.append(le)

            proxy = endpoints.get("admet_proxy_score", {})
            flags = [f for f in (proxy.get("text") or "").split(",") if f]
            low_conf = [e for e in endpoints.values() if e["confidence"] == "low_confidence"]
            results.append(
                scoring.priority(
                    cmpd_id=cmpd_id,
                    per_target_z=per_target_z,
                    admet=proxy.get("value") or 0.0,
                    druglike=_druglike(endpoints),
                    novelty=novelty.get(cmpd_id, 0.5),
                    low_conf_fraction=len(low_conf) / max(len(endpoints), 1),
                    flags=flags,
                    config=protocol.scoring,
                    best_le=max(les) if les else None,
                    aggregate=args.aggregate,
                )
            )

        ranked = scoring.rank(results)
        db.insert_many(conn, "scores", [
            {
                "run_id": run_id, "cmpd_id": s.cmpd_id, "z_affinity": s.z_affinity,
                "admet_score": s.admet_score, "druglike_score": s.druglike_score,
                "novelty_score": s.novelty_score, "confidence_factor": s.confidence_factor,
                "priority": s.priority, "tier": s.tier, "flags": ";".join(s.flags),
            }
            for s in ranked
        ])

    out = write_guard(lay.results_dir(run_id) / "ranking.csv", lay.root)
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "cmpd_id", "tier", "priority", "z_affinity", "best_le",
                    "admet_score", "druglike_score", "novelty_score", "confidence_factor", "flags"])
        for i, s in enumerate(ranked, start=1):
            w.writerow([i, s.cmpd_id, s.tier, s.priority, s.z_affinity, s.best_le,
                        s.admet_score, s.druglike_score, s.novelty_score, s.confidence_factor,
                        ";".join(s.flags)])

    write_json(lay.results_dir(run_id) / "scoring_meta.json", {
        "run_id": run_id,
        "aggregate": args.aggregate,
        "weights": protocol.scoring.weights.model_dump(),
        "normalize_requested": protocol.scoring.normalize,
        "target_stats": {t: {"basis": s.basis, "n": s.n, "mean": round(s.mean, 3),
                             "sd": round(s.sd, 3)} for t, s in stats.items()},
        "targets_excluded_unverified": sorted(excluded),
        "novelty_assessed": novelty_assessed,
        "docking_available": bool(best),
    }, root=lay.root)

    print(f"순위 {len(ranked)}건 → {out}")
    if not best:
        print("  주의: 도킹 결과가 없어 affinity 항은 0 으로 들어갔다 (물성·약물성만 반영된 순위)")
    for s in ranked[:10]:
        print(f"  {s.priority:7.3f}  {s.tier:8s}  {s.cmpd_id}  {';'.join(s.flags)}")
    return 0


def _druglike(endpoints: dict) -> float:
    from m4_screen.physchem import druglike_score

    d = {k: (v["value"] or 0.0) for k, v in endpoints.items() if v["value"] is not None}
    needed = {"qed", "mw", "clogp"}
    if not needed <= d.keys():
        return 0.0
    return druglike_score(d)


def _load_decoys(lay, aff_by_target: dict[str, list[float]]) -> dict[str, list[float]]:
    """data/decoys/<PDB>/affinities.json 이 있으면 그 분포를 정규화 기준으로 쓴다."""
    out: dict[str, list[float]] = {}
    for target in aff_by_target:
        p = lay.decoy_dir(target) / "affinities.json"
        if p.exists():
            out[target] = json.loads(p.read_text(encoding="utf-8"))
    return out


def _report_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--top", type=int, default=20, help="후보 카드에 실을 상위 건수")


@arg_config(_report_args)
def report(args: argparse.Namespace) -> int:
    """Jinja2 템플릿으로 Markdown 보고서를 생성한다 (docx/PDF 는 Pandoc 으로 변환)."""
    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    results = lay.results_dir(run_id)

    ranking_path = results / "ranking.csv"
    if not ranking_path.exists():
        log.error("%s 가 없다. m5_report score 를 먼저 돌려라", ranking_path)
        return 1

    try:
        from jinja2 import Environment, FileSystemLoader, StrictUndefined
    except ImportError:
        log.error("Jinja2 미설치: pip install jinja2")
        return 3

    with ranking_path.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    def _json_or(name: str, default):
        p = results / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

    with db.connect(lay.db) as conn:
        run = db.fetch(conn, "SELECT * FROM runs WHERE run_id = ?", (run_id,))
        targets = db.fetch(conn, "SELECT * FROM targets WHERE run_id = ?", (run_id,))
        gates = db.fetch(conn, "SELECT * FROM gate_approvals WHERE run_id = ?", (run_id,))

    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    md = env.get_template("report.md.j2").render(
        run_id=run_id,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        protocol=protocol,
        run=dict(run[0]) if run else {},
        targets=[dict(t) for t in targets],
        gates=[dict(g) for g in gates],
        ranking=rows,
        top=rows[: args.top],
        ligand_prep=_json_or("ligand_prep_summary.json", {}),
        scoring_meta=_json_or("scoring_meta.json", {}),
        qc=_json_or("qc_docking.json", {}),
        qc_summary=_json_or("qc_summary.json", {}),
    )

    out = write_guard(lay.report_dir(run_id) / f"{run_id}_report.md", lay.root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(f"보고서 → {out}")
    print("  docx/PDF 변환: pandoc <md> -o <docx>  (pandoc 설치 필요)")
    return 0


main = build_dispatcher("m5_report", "통합 해석·우선순위·리포트", {"score": score, "report": report})

if __name__ == "__main__":
    raise SystemExit(main(None))
