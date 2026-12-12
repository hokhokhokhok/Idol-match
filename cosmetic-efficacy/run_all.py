"""한 번에 실행: 1~4단계를 순서대로 돌리고 끝나면 web/index.html을 연다.

    python run_all.py            # 전체 성분 × 8개 효능
    python run_all.py --pilot    # 파일럿: 성분 200개 × 효능 5개(미백·주름·장벽·항염·항산화)
    python run_all.py --skip-fetch   # 수집 없이 점수 계산·내보내기만 (가중치/키워드 M 재계산)
    python run_all.py --no-open      # 끝나고 브라우저를 열지 않음

처음 실행하면 config.yaml을 자동으로 만들고 NCBI API 키를 한 번만 묻습니다.
중간에 꺼도(Ctrl+C) 다시 실행하면 이어서 수집합니다.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
REQUIRED = {"Bio": "biopython", "requests": "requests", "pandas": "pandas", "yaml": "pyyaml",
            "openpyxl": "openpyxl", "xlrd": "xlrd"}


def ensure_packages():
    missing = [pkg for mod, pkg in REQUIRED.items() if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    print(f"필요한 패키지를 설치합니다: {', '.join(missing)}")
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", *missing]
    if subprocess.call(cmd) != 0 and subprocess.call(cmd + ["--user"]) != 0:
        print("패키지 설치에 실패했습니다. 다음 명령을 직접 실행해 주세요:")
        print(f"  {sys.executable} -m pip install -r requirements.txt")
        sys.exit(1)


def offer_downloaded_keywords():
    """화면의 '키워드 사전' 탭에서 받은 keywords.json이 다운로드 폴더에 있으면 반영할지 묻는다."""
    target = ROOT / "data" / "keywords.json"
    downloads = Path.home() / "Downloads"
    if not downloads.is_dir() or not sys.stdin.isatty():
        return
    cands = sorted(downloads.glob("keywords*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not cands or cands[0].stat().st_mtime <= target.stat().st_mtime:
        return
    new = cands[0]
    try:
        data = json.loads(new.read_text(encoding="utf-8"))
        assert isinstance(data, dict) and all("core" in v for v in data.values())
    except Exception:
        return
    ans = input(f"다운로드 폴더에 새 키워드 사전({new.name})이 있습니다. 반영할까요? [Y/n]: ").strip().lower()
    if ans in ("", "y", "yes", "ㅛ"):
        backup = target.with_name(f"keywords.backup-{time.strftime('%Y%m%d-%H%M%S')}.json")
        shutil.copy2(target, backup)
        shutil.copy2(new, target)
        print(f"→ 반영했습니다 (이전 사전은 {backup.name}로 백업). 바뀐 효능만 다시 수집합니다.")


def run_stage(script: str, extra: list[str]) -> None:
    rc = subprocess.call([sys.executable, str(SRC / script), *extra], cwd=SRC)
    if rc == 130:
        raise KeyboardInterrupt
    if rc != 0:
        print(f"\n{script} 단계에서 오류가 났습니다(코드 {rc}). 위 메시지를 확인한 뒤 다시 실행하면 이어서 진행합니다.")
        sys.exit(rc)


def main():
    args = sys.argv[1:]
    ensure_packages()
    sys.path.insert(0, str(SRC))
    from common import load_config  # noqa: E402  (패키지 설치 후 import)

    load_config(ask=True)  # 없으면 생성 + API 키 1회 질문
    offer_downloaded_keywords()
    extra = ["--pilot"] if "--pilot" in args else []
    t0 = time.time()
    try:
        stages = ["00_fetch_library.py", "01_build_master.py", "02_fetch_pubmed.py", "05_focus_discovery.py", "03_score.py", "04_export_json.py"]
        if "--skip-fetch" in args:
            stages = ["03_score.py", "04_export_json.py"]
        for s in stages:
            print()
            run_stage(s, extra)
    except KeyboardInterrupt:
        print("\n중단했습니다. 다시 `python run_all.py" + (" --pilot" if extra else "") + "`를 실행하면 이어서 진행합니다.")
        sys.exit(130)
    print(f"\n완료 ({(time.time() - t0) / 60:.1f}분).")
    # --focus: 오토파지·멜라노파지 소재 탐색 화면을 연다
    page = ROOT / "web" / ("autophagy.html" if "--focus" in args else "index.html")
    if "--no-open" not in args:
        print(f"화면을 엽니다: {page}")
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    main()
