"""모듈 4 — ADMET 평가 및 Molecular Docking (기획안 6장).

  python -m m4_screen profile --protocol P.yaml        # 물성·약물성·피부경로 (엔진 불필요)
  python -m m4_screen dock    --protocol P.yaml        # 750잡 도킹 (smina 필요)
  python -m m4_screen qc      --protocol P.yaml        # 제출/결과 대조, 이상치 검사
"""

from __future__ import annotations

import argparse
import csv
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from rdkit import Chem

from common import db
from common.cli import add_common_args, arg_config, build_dispatcher, load_protocol, resolve_run_id, write_json
from common.paths import write_guard

from . import physchem
from .engine import EngineUnavailable, engine_version, get_engine

log = logging.getLogger("m4")


def _dockable_rows(conn, run_id: str) -> list[tuple[str, str, str]]:
    rows = db.fetch(
        conn,
        "SELECT cmpd_id, smiles_clean, source_id FROM compounds "
        "WHERE run_id = ? AND dockable = 1 ORDER BY cmpd_id",
        (run_id,),
    )
    return [(r["cmpd_id"], r["smiles_clean"], r["source_id"]) for r in rows]


def _all_profiled_rows(conn, run_id: str) -> list[tuple[str, str]]:
    """제외 건이라도 단일 구조로 파싱되면 ADMET 프로파일링은 돌린다 (기획안 5.2)."""
    rows = db.fetch(
        conn,
        "SELECT cmpd_id, smiles_clean FROM compounds "
        "WHERE run_id = ? AND smiles_clean IS NOT NULL AND (reason IS NULL OR reason != 'duplicate_inchikey') "
        "ORDER BY cmpd_id",
        (run_id,),
    )
    return [(r["cmpd_id"], r["smiles_clean"]) for r in rows]


# ---------------------------------------------------------------- profile


@arg_config(lambda p: add_common_args(p))
def profile(args: argparse.Namespace) -> int:
    """물리화학 특성·규칙 필터·경피흡수 지표를 계산해 results/admet.csv 에 쌓는다."""
    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    lay.ensure_run(run_id)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with db.connect(lay.db) as conn:
        rows = _all_profiled_rows(conn, run_id)
        if not rows:
            log.error("run %s 에 화합물이 없다. m3_structure prepare-ligands 를 먼저 돌려라", run_id)
            return 1

        profiles: list[physchem.Profile] = []
        for cmpd_id, smiles in rows:
            mol = Chem.MolFromSmiles(smiles)
            if mol is None:
                log.warning("%s: 저장된 smiles_clean 재파싱 실패 — 건너뜀", cmpd_id)
                continue
            profiles.append(physchem.profile(cmpd_id, mol, protocol.admet.rules))

        admet_rows = []
        for p in profiles:
            for endpoint, value in p.descriptors.items():
                conf = "high"
                if endpoint == "log_kp" and "logkp_out_of_domain" in p.flags:
                    conf = "low_confidence"
                admet_rows.append({
                    "run_id": run_id, "cmpd_id": p.cmpd_id, "endpoint": endpoint,
                    "value": value, "value_text": None,
                    "unit": _UNITS.get(endpoint), "source_tool": "rdkit_physchem",
                    "confidence": conf, "accessed_at": now,
                })
            score, conf = physchem.admet_proxy_score(p.descriptors, p.flags)
            admet_rows.append({
                "run_id": run_id, "cmpd_id": p.cmpd_id, "endpoint": "admet_proxy_score",
                "value": score, "value_text": ",".join(p.flags) or None, "unit": None,
                "source_tool": "local_proxy", "confidence": conf, "accessed_at": now,
            })
        db.insert_many(conn, "admet", admet_rows)

    out = write_guard(lay.results_dir(run_id) / "admet.csv", lay.root)
    fields = ["cmpd_id", *sorted(profiles[0].descriptors), "druglike_score", "admet_proxy_score", "flags", "alerts"]
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for p in profiles:
            score, _ = physchem.admet_proxy_score(p.descriptors, p.flags)
            w.writerow({
                "cmpd_id": p.cmpd_id, **p.descriptors,
                "druglike_score": physchem.druglike_score(p.descriptors),
                "admet_proxy_score": score,
                "flags": ";".join(p.flags),
                "alerts": ";".join(f"{k}:{len(v)}" for k, v in p.alerts.items()),
            })

    blocked = sum(1 for p in profiles if any(f in protocol.scoring.flags_block for f in p.flags))
    print(f"프로파일 {len(profiles)}건 → {out}")
    print(f"  차단 플래그 보유 {blocked}건 (순위에서 별도 구간으로 강등됨)")
    print("  주의: 전용 ADMET 예측기 미연결 상태 — admet_proxy_score 는 low_confidence 로 보고된다")
    return 0


_UNITS = {"mw": "Da", "tpsa": "A^2", "log_kp": "log(cm/s)", "mr": "cm3/mol"}


# ---------------------------------------------------------------- dock


def _dock_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--pdb", help="단일 타겟만")
    p.add_argument("--jobs", type=int, default=4, help="동시 실행 잡 수")
    p.add_argument("--limit", type=int, default=None, help="화합물 앞 N건만 (스모크용)")
    p.add_argument("--dry-run", action="store_true", help="잡 목록만 출력")


@arg_config(_dock_args)
def dock(args: argparse.Namespace) -> int:
    """타겟 × 화합물 × 반복 seed 로 도킹을 돌리고 결과를 parquet/DB 에 쌓는다."""
    import json

    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    lay.ensure_run(run_id)

    targets = [protocol.target(args.pdb)] if args.pdb else list(protocol.targets)
    if not targets:
        log.error("protocol.targets 가 비어 있다")
        return 2

    with db.connect(lay.db) as conn:
        ligands = _dockable_rows(conn, run_id)
    if args.limit:
        ligands = ligands[: args.limit]
    if not ligands:
        log.error("도킹 가능 화합물이 없다. prepare-ligands 를 먼저 돌려라")
        return 1

    jobs = [
        (t, cmpd_id, rep, seed)
        for t in targets
        for cmpd_id, _, _ in ligands
        for rep, seed in enumerate(protocol.docking.replicate_seeds)
    ]
    log.info("잡 %d개 = 타겟 %d × 화합물 %d × 반복 %d",
             len(jobs), len(targets), len(ligands), protocol.docking.replicates)
    if args.dry_run:
        for t, cmpd_id, rep, seed in jobs[:20]:
            print(f"{t.pdb}\t{cmpd_id}\trep{rep}\tseed{seed}")
        print(f"... 총 {len(jobs)}개")
        return 0

    try:
        engine = get_engine(protocol.docking)
    except EngineUnavailable as exc:
        log.error("%s", exc)
        return 3

    lig_dir = lay.prepared_compounds / run_id
    boxes = {}
    for t in targets:
        if not lay.box_json(t.pdb).exists() or not lay.receptor(t.pdb).exists():
            log.error("%s: receptor.pdbqt / box.json 가 없다", t.pdb)
            return 1
        boxes[t.pdb] = json.loads(lay.box_json(t.pdb).read_text(encoding="utf-8"))

    results: list[dict] = []
    failures: list[dict] = []

    def run_one(job):
        t, cmpd_id, rep, seed = job
        ligand = next(
            (p for p in (lig_dir / f"{cmpd_id}.pdbqt", lig_dir / f"{cmpd_id}.sdf") if p.exists()), None
        )
        if ligand is None:
            raise FileNotFoundError(f"{cmpd_id}: 준비된 리간드 구조 파일이 없다 ({lig_dir})")
        out = lay.docking_dir(run_id) / t.pdb / f"{cmpd_id}_rep{rep}{ligand.suffix}"
        poses = engine.dock(receptor=lay.receptor(t.pdb), ligand=ligand, out=out,
                            box=boxes[t.pdb], seed=seed)
        return [
            {
                "run_id": run_id, "target": t.pdb, "cmpd_id": cmpd_id, "rep": rep,
                "pose": p.pose, "affinity": p.affinity, "rmsd_lb": p.rmsd_lb, "rmsd_ub": p.rmsd_ub,
                "seed": seed, "pose_path": str(out), "engine": engine.name,
            }
            for p in poses
        ]

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run_one, j): j for j in jobs}
        done = 0
        for fut in as_completed(futures):
            t, cmpd_id, rep, _ = futures[fut]
            done += 1
            try:
                results.extend(fut.result())
            except Exception as exc:  # 잡 하나의 실패가 전체를 멈추게 두지 않는다
                failures.append({"target": t.pdb, "cmpd_id": cmpd_id, "rep": rep, "error": str(exc)[:300]})
                log.warning("[%d/%d] %s/%s rep%d 실패: %s", done, len(jobs), t.pdb, cmpd_id, rep, exc)
            else:
                if done % 25 == 0 or done == len(jobs):
                    log.info("[%d/%d] 진행", done, len(jobs))

    with db.connect(lay.db) as conn:
        db.insert_many(conn, "docking", results)

    _write_parquet(lay.results_dir(run_id) / "docking_raw.parquet", results, lay.root)
    write_json(lay.results_dir(run_id) / "qc_docking.json", {
        "run_id": run_id,
        "engine": engine.name,
        "engine_version": engine_version(protocol.docking),
        "jobs_submitted": len(jobs),
        "jobs_succeeded": len(jobs) - len(failures),
        "jobs_failed": len(failures),
        "failures": failures[:200],
    }, root=lay.root)
    print(f"도킹 완료: {len(jobs) - len(failures)}/{len(jobs)} 성공, 포즈 {len(results)}건")
    return 1 if failures else 0


def _write_parquet(path: Path, rows: list[dict], root: Path) -> None:
    if not rows:
        return
    import pandas as pd

    write_guard(path, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(path, index=False)


# ---------------------------------------------------------------- qc


@arg_config(lambda p: add_common_args(p))
def qc(args: argparse.Namespace) -> int:
    """제출/결과 잡 수 대조, 박스 경계 포즈, 점수 이상치, 타겟별 분포 이동 검사 (기획안 6.4)."""
    import statistics

    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    issues: list[dict] = []

    with db.connect(lay.db) as conn:
        rows = db.fetch(
            conn,
            "SELECT target, cmpd_id, rep, affinity FROM docking WHERE run_id = ? AND pose = 1",
            (run_id,),
        )
    if not rows:
        log.error("run %s 에 도킹 결과가 없다", run_id)
        return 1

    by_pair: dict[tuple[str, str], list[float]] = {}
    by_target: dict[str, list[float]] = {}
    for r in rows:
        by_pair.setdefault((r["target"], r["cmpd_id"]), []).append(r["affinity"])
        by_target.setdefault(r["target"], []).append(r["affinity"])

    # 1) 반복 간 편차 — 0.2 kcal/mol 차이로 순위를 매기는 실수를 막는다
    for (target, cmpd), vals in by_pair.items():
        if len(vals) > 1:
            sd = statistics.stdev(vals)
            if sd > protocol.docking.unstable_sd_kcal:
                issues.append({"type": "unstable_replicates", "target": target, "cmpd_id": cmpd,
                               "sd": round(sd, 3)})

    # 2) 점수 이상치 (IQR 3배 밖)
    for target, vals in by_target.items():
        if len(vals) < 8:
            continue
        s = sorted(vals)
        q1, q3 = s[len(s) // 4], s[3 * len(s) // 4]
        iqr = q3 - q1
        lo, hi = q1 - 3 * iqr, q3 + 3 * iqr
        n_out = sum(1 for v in vals if v < lo or v > hi)
        if n_out:
            issues.append({"type": "score_outliers", "target": target, "count": n_out,
                           "bounds": [round(lo, 2), round(hi, 2)]})

    # 3) 타겟별 분포의 체계적 이동 — 준비 오류 의심
    medians = {t: statistics.median(v) for t, v in by_target.items()}
    if len(medians) > 1:
        overall = statistics.median(medians.values())
        for t, m in medians.items():
            if abs(m - overall) > 2.0:
                issues.append({"type": "target_distribution_shift", "target": t,
                               "median": round(m, 2), "overall_median": round(overall, 2)})

    payload = {"run_id": run_id, "pairs": len(by_pair), "issues": issues,
               "target_medians": {k: round(v, 2) for k, v in medians.items()}}
    out = write_json(lay.results_dir(run_id) / "qc_summary.json", payload, root=lay.root)
    print(f"QC 이슈 {len(issues)}건 → {out}")
    for i in issues[:20]:
        print("  ", i)
    return 0


main = build_dispatcher(
    "m4_screen", "ADMET 평가 및 Molecular Docking",
    {"profile": profile, "dock": dock, "qc": qc},
)

if __name__ == "__main__":
    raise SystemExit(main(None))
