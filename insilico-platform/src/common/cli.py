"""여섯 모듈이 공유하는 CLI 보조 유틸."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .paths import layout, write_guard
from .schema import Protocol

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s | %(message)s"


def setup_logging(verbose: bool = False, logfile: Path | None = None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if logfile:
        logfile.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(logfile, encoding="utf-8"))
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format=LOG_FORMAT,
        handlers=handlers,
        force=True,
    )


def add_common_args(
    p: argparse.ArgumentParser, *, protocol: bool = True, run_id: bool | str = True
) -> None:
    """--protocol / --run-id / --root / -v 를 붙인다.

    run_id="required" 면 --run-id 를 필수로, False 면 아예 붙이지 않는다
    (커맨드가 직접 다른 조건으로 선언할 때).
    """
    if protocol:
        p.add_argument("--protocol", required=True, type=Path, help="protocol.yaml 경로")
    if run_id:
        p.add_argument(
            "--run-id",
            required=(run_id == "required"),
            help="생략하면 protocol 에서 파생" if run_id is True else "대상 run_id",
        )
    p.add_argument("--root", type=Path, default=None, help="플랫폼 루트 (기본: 저장소 루트)")
    p.add_argument("-v", "--verbose", action="store_true")


def load_protocol(args: argparse.Namespace) -> Protocol:
    return Protocol.load(args.protocol)


def resolve_run_id(args: argparse.Namespace, protocol: Protocol) -> str:
    from .provenance import make_run_id

    return args.run_id or make_run_id(protocol)


def write_json(path: Path, payload: Any, *, root: Path | None = None) -> Path:
    path = write_guard(path, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    return path


def build_dispatcher(
    prog: str, description: str, commands: dict[str, Callable[[argparse.Namespace], int]]
) -> Callable[[list[str] | None], int]:
    """서브커맨드 이름 -> (파서 설정 + 핸들러) 를 받아 main() 을 만든다."""

    def main(argv: list[str] | None = None) -> int:
        parser = argparse.ArgumentParser(prog=prog, description=description)
        sub = parser.add_subparsers(dest="command", required=True)
        for name, fn in commands.items():
            cmd = sub.add_parser(name, help=(fn.__doc__ or "").strip().splitlines()[0] if fn.__doc__ else None)
            configure = getattr(fn, "configure", None)
            if configure:
                configure(cmd)
            cmd.set_defaults(_handler=fn)
        args = parser.parse_args(argv)
        setup_logging(getattr(args, "verbose", False))
        if getattr(args, "root", None):
            lay = layout(args.root)
        else:
            lay = layout()
        args.layout = lay
        return int(args._handler(args) or 0)

    return main


def arg_config(configure: Callable[[argparse.ArgumentParser], None]):
    """핸들러 함수에 파서 설정을 붙이는 데코레이터."""

    def deco(fn):
        fn.configure = configure
        return fn

    return deco
