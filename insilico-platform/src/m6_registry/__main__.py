"""모듈 6 — 프로젝트 관리·QC·재현성 레지스트리 (기획안 8장).

  python -m m6_registry runs
  python -m m6_registry show    --run-id ...
  python -m m6_registry sync    --protocol P.yaml      # box/redock 산출물을 targets 테이블에 반영
  python -m m6_registry approve --protocol P.yaml --gate m2_targets --approver 홍길동
  python -m m6_registry doctor                         # 외부 도구 설치 상태 점검
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys

from common import db
from common.cli import add_common_args, arg_config, build_dispatcher, load_protocol, resolve_run_id

log = logging.getLogger("m6")


def _runs_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p, protocol=False)
    p.add_argument("--limit", type=int, default=20)


@arg_config(_runs_args)
def runs(args: argparse.Namespace) -> int:
    """실행 레지스트리 목록."""
    lay = args.layout
    if not lay.db.exists():
        print("아직 실행 기록이 없다 (platform.db 없음)")
        return 0
    with db.connect(lay.db) as conn:
        rows = db.fetch(
            conn,
            "SELECT run_id, status, created_at, code_commit, note FROM runs "
            "ORDER BY created_at DESC LIMIT ?",
            (args.limit,),
        )
    if not rows:
        print("실행 기록 없음")
        return 0
    print(f"{'run_id':44s} {'status':8s} {'created_at':20s} commit")
    for r in rows:
        print(f"{r['run_id']:44s} {r['status']:8s} {r['created_at']:20s} {(r['code_commit'] or '-')[:16]}")
    return 0


def _show_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p, protocol=False, run_id="required")


@arg_config(_show_args)
def show(args: argparse.Namespace) -> int:
    """한 실행의 메타데이터·집계를 출력한다 (반년 뒤 '그 숫자 어떻게 나왔나'에 답하는 화면)."""
    lay = args.layout
    with db.connect(lay.db) as conn:
        run = db.fetch(conn, "SELECT * FROM runs WHERE run_id = ?", (args.run_id,))
        if not run:
            print(f"run {args.run_id} 없음", file=sys.stderr)
            return 1
        r = dict(run[0])
        protocol_yaml = r.pop("protocol_yaml")
        for k, v in r.items():
            print(f"{k:14s} {v}")
        counts = {
            "compounds": "SELECT COUNT(*) c FROM compounds WHERE run_id = ?",
            "compounds_dockable": "SELECT COUNT(*) c FROM compounds WHERE run_id = ? AND dockable = 1",
            "targets": "SELECT COUNT(*) c FROM targets WHERE run_id = ?",
            "docking_poses": "SELECT COUNT(*) c FROM docking WHERE run_id = ?",
            "admet_rows": "SELECT COUNT(*) c FROM admet WHERE run_id = ?",
            "scores": "SELECT COUNT(*) c FROM scores WHERE run_id = ?",
        }
        print()
        for label, sql in counts.items():
            print(f"{label:20s} {db.fetch(conn, sql, (args.run_id,))[0]['c']}")
        gates = db.fetch(conn, "SELECT * FROM gate_approvals WHERE run_id = ?", (args.run_id,))
        print("\n리뷰 게이트:")
        if not gates:
            print("  (승인 기록 없음)")
        for g in gates:
            print(f"  {g['gate']:18s} {g['approver']} @ {g['approved_at']} {g['comment'] or ''}")
        if args.verbose:
            print("\nprotocol snapshot:")
            print(json.dumps(json.loads(protocol_yaml), ensure_ascii=False, indent=2))
    return 0


@arg_config(lambda p: add_common_args(p))
def sync(args: argparse.Namespace) -> int:
    """data/targets/<PDB>/ 의 box.json·redock_report.json 을 targets 테이블에 반영한다."""
    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    lay.ensure_run(run_id)
    rows = []
    for t in protocol.targets:
        box = lay.box_json(t.pdb)
        rep = lay.redock_report(t.pdb)
        redock = json.loads(rep.read_text(encoding="utf-8")) if rep.exists() else {}
        verdict = redock.get("verdict", "not_run")
        rows.append({
            "run_id": run_id, "uniprot": t.uniprot, "pdb_id": t.pdb, "label": t.label,
            "resolution": None,
            "site_json": box.read_text(encoding="utf-8") if box.exists() else None,
            "redock_rmsd": redock.get("rmsd"),
            "verified": int(verdict == "pass"),
            "verdict": verdict,
        })
    with db.connect(lay.db) as conn:
        if not db.fetch(conn, "SELECT 1 FROM runs WHERE run_id = ?", (run_id,)):
            from common import provenance

            db.upsert(conn, "runs", {
                "run_id": run_id, "project_id": protocol.project.id,
                "protocol_yaml": protocol.canonical_json(), "status": "running",
                **provenance.collect(protocol, lay.root, []),
            })
        db.insert_many(conn, "targets", rows)
    for r in rows:
        print(f"{r['pdb_id']:6s} verdict={r['verdict']:8s} rmsd={r['redock_rmsd']} verified={r['verified']}")
    return 0


def _approve_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--gate", required=True, choices=["m2_targets", "m5_interpretation"])
    p.add_argument("--approver", required=True)
    p.add_argument("--comment", default=None)


@arg_config(_approve_args)
def approve(args: argparse.Namespace) -> int:
    """리뷰 게이트 승인을 기록한다. 승인자·시각이 보고서에 그대로 인쇄된다."""
    protocol = load_protocol(args)
    lay = args.layout
    run_id = resolve_run_id(args, protocol)
    with db.connect(lay.db) as conn:
        if not db.fetch(conn, "SELECT 1 FROM runs WHERE run_id = ?", (run_id,)):
            log.error("run %s 이 레지스트리에 없다. m1_protocol init-run 을 먼저 돌려라", run_id)
            return 1
        db.upsert(conn, "gate_approvals", {
            "run_id": run_id, "gate": args.gate,
            "approver": args.approver, "comment": args.comment,
        })
    print(f"✓ {run_id} / {args.gate} 승인 기록 ({args.approver})")
    return 0


# 외부 도구: 없으면 어느 단계가 막히는지 함께 알린다
_TOOLS = {
    "smina": "모듈 4 도킹",
    "obabel": "PDBQT 변환, redock 리간드 준비",
    "pandoc": "보고서 docx/PDF 변환",
    "fpocket": "site.mode=fpocket 포켓 탐색",
    "snakemake": "워크플로 오케스트레이션",
}
_PKGS = {
    "rdkit": "화합물 처리 (필수)",
    "pydantic": "protocol.yaml 검증 (필수)",
    "pandas": "결과 테이블 (필수)",
    "pyarrow": "parquet 출력",
    "jinja2": "보고서 생성",
    "pdbfixer": "단백질 준비",
    "openmm": "양성자화",
    "propka": "pKa 예측",
    "meeko": "리간드 PDBQT",
    "dimorphite_dl": "pH 이온화 보정",
}


@arg_config(lambda p: add_common_args(p, protocol=False))
def doctor(args: argparse.Namespace) -> int:
    """설치 상태 점검. 무엇이 없어서 어느 단계가 막히는지 한 화면에 보여준다."""
    import importlib.util

    print("== 실행 파일 ==")
    missing = 0
    for name, why in _TOOLS.items():
        path = shutil.which(name)
        print(f"  {'✓' if path else '✗'} {name:12s} {path or '미설치':40s} {why}")
        missing += 0 if path else 1
    print("\n== 파이썬 패키지 ==")
    for name, why in _PKGS.items():
        ok = importlib.util.find_spec(name) is not None
        print(f"  {'✓' if ok else '✗'} {name:16s} {'' if ok else '미설치':10s} {why}")
        missing += 0 if ok else 1
    print(f"\n미설치 {missing}건. environment.yml 로 한 번에 맞출 수 있다:")
    print("  conda env create -f environment.yml && conda activate insilico")
    return 0


main = build_dispatcher(
    "m6_registry", "프로젝트 관리·QC·재현성 레지스트리",
    {"runs": runs, "show": show, "sync": sync, "approve": approve, "doctor": doctor},
)

if __name__ == "__main__":
    raise SystemExit(main(None))
