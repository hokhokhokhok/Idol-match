"""모듈 1 — 분석 설계·프로토콜 관리 (기획안 3장).

  python -m m1_protocol validate  --protocol protocol/X.yaml
  python -m m1_protocol init-run  --protocol protocol/X.yaml
  python -m m1_protocol show      --protocol protocol/X.yaml
"""

from __future__ import annotations

import argparse
import logging
import sys

from pydantic import ValidationError

from common import db, provenance
from common.cli import add_common_args, arg_config, build_dispatcher, load_protocol, resolve_run_id
from common.schema import Protocol

log = logging.getLogger("m1")


@arg_config(lambda p: add_common_args(p))
def validate(args: argparse.Namespace) -> int:
    """protocol.yaml 을 스키마로 검증하고 설정 해시를 출력한다."""
    try:
        protocol = Protocol.load(args.protocol)
    except ValidationError as exc:
        print(f"✗ {args.protocol} 검증 실패\n", file=sys.stderr)
        for err in exc.errors():
            loc = ".".join(str(x) for x in err["loc"]) or "(root)"
            print(f"  - {loc}: {err['msg']}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"✗ {args.protocol}: {exc}", file=sys.stderr)
        return 1

    print(f"✓ {args.protocol} 유효")
    print(f"  project      {protocol.project.id} — {protocol.project.objective}")
    print(f"  protocol_sha {protocol.protocol_sha}")
    print(f"  run_id       {provenance.make_run_id(protocol)}")
    print(f"  targets      {len(protocol.targets)}개 " + ("(모듈 2 미확정)" if not protocol.targets else ""))
    for t in protocol.targets:
        print(f"    - {t.pdb} / {t.uniprot} / site={t.site.mode.value} / rmsd≤{t.redock_rmsd_max}")
    print(f"  library      {protocol.library.source}")
    print(f"  docking      {protocol.docking.engine} ex={protocol.docking.exhaustiveness} "
          f"seeds={protocol.docking.replicate_seeds}")
    w = protocol.scoring.weights
    print(f"  weights      affinity={w.affinity} admet={w.admet} druglike={w.druglike} novelty={w.novelty}")
    if not protocol.admet.allow_external_upload:
        print("  외부 전송    금지 (사내 미출원 물질 구조 보호)")
    return 0


def _init_run_args(p: argparse.ArgumentParser) -> None:
    add_common_args(p)
    p.add_argument("--note", default=None, help="이 실행에 대한 메모")
    p.add_argument("--status", default="queued", choices=["queued", "running"])


@arg_config(_init_run_args)
def init_run(args: argparse.Namespace) -> int:
    """run_id 를 확정하고 runs/<run_id>/ 와 레지스트리 레코드를 만든다."""
    protocol = load_protocol(args)
    run_id = resolve_run_id(args, protocol)
    lay = args.layout
    lay.ensure_run(run_id)

    inputs = [lay.root / protocol.library.source]
    inputs += [lay.raw_pdb(t.pdb) for t in protocol.targets]
    meta = provenance.collect(protocol, lay.root, inputs)

    with db.connect(lay.db) as conn:
        db.upsert(
            conn,
            "runs",
            {
                "run_id": run_id,
                "project_id": protocol.project.id,
                "protocol_yaml": protocol.canonical_json(),
                "status": args.status,
                "note": args.note,
                **meta,
            },
        )
    log.info("run %s 등록 (%s)", run_id, lay.run_dir(run_id))
    for k, v in meta.items():
        log.info("  %-12s %s", k, v)
    print(run_id)
    return 0


@arg_config(lambda p: add_common_args(p))
def show(args: argparse.Namespace) -> int:
    """정규화된 설정 JSON 을 그대로 출력한다 (해시 계산 입력과 동일)."""
    print(load_protocol(args).canonical_json())
    return 0


main = build_dispatcher(
    "m1_protocol",
    "분석 설계·프로토콜 관리",
    {"validate": validate, "init-run": init_run, "show": show},
)

if __name__ == "__main__":
    raise SystemExit(main(None))
