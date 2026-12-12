#!/usr/bin/env python3
"""대시보드를 파일 하나짜리 HTML 리포트로 만든다 (서버 없이 더블클릭으로 열림, 메일 첨부·공유용).

  python scripts/build_standalone.py --out radar-report.html                 # data/ 전체
  python scripts/build_standalone.py --data-dir /tmp/radar/data --days 30 --out report.html

CSS·JS·데이터(index.json + 날짜별 JSON)를 모두 HTML 안에 넣는다. 초록 원문은 원래 저장하지 않으므로 들어가지 않는다.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _js_json(obj) -> str:
    # </script> 조기 종료 방지
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def build(data_dir: Path, days: int | None = None) -> str:
    index = json.loads((data_dir / "index.json").read_text(encoding="utf-8"))
    if days:
        index["days"] = index.get("days", [])[:days]
    bundle = {"index.json": index}
    for d in index.get("days", []):
        p = data_dir / f"{d['date']}.json"
        if p.exists():
            bundle[p.name] = json.loads(p.read_text(encoding="utf-8"))

    html = (WEB / "index.html").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    html = html.replace('<link rel="stylesheet" href="style.css">', f"<style>\n{css}\n</style>")
    html = html.replace('<script src="app.js"></script>', f"<script>window.RADAR_DATA={_js_json(bundle)};</script>\n<script>\n{js}\n</script>")
    return html


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--days", type=int, help="최근 N회 브리핑만 넣기 (기본: 전체)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    html = build(Path(a.data_dir), a.days)
    Path(a.out).write_text(html, encoding="utf-8")
    print(f"{a.out} ({len(html.encode()) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
