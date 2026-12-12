"""공통 유틸: 경로, config.yaml 자동 생성, DB 연결, 속도 제한, 진행률 표시."""
from __future__ import annotations

import json
import os
import random
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
WEB = ROOT / "web"
DB_PATH = DATA / "ingredients.db"
KEYWORDS_PATH = DATA / "keywords.json"
FOCUS_PATH = DATA / "focus_autophagy.json"   # 중점 탐색 축(오토파지·선택적 오토파지·멜라노파지)
EXCLUDE_PATH = DATA / "exclude.txt"
CONFIG_PATH = ROOT / "config.yaml"

DEFAULT_WEIGHTS = {"V": 0.25, "E": 0.30, "R": 0.15, "M": 0.15, "T": 0.10, "G": 0.15}
PILOT_N_INGREDIENTS = 200
PILOT_EFFECTS = ["미백", "주름", "장벽", "항염", "항산화"]

# 출력이 cp949 콘솔(윈도우)에서도 깨지지 않게
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


# ---------------------------------------------------------------- config
def _default_config_text(api_key: str = "") -> str:
    return (
        "# 자동 생성된 설정 파일입니다. 직접 수정하지 않아도 됩니다.\n"
        "ncbi_email: youknow@lghnh.com\n"
        f'ncbi_api_key: "{api_key}"        # 비어 있으면 키 없이 동작(초당 3회), 있으면 초당 10회\n'
        "weights: {V: 0.25, E: 0.30, R: 0.15, M: 0.15, T: 0.10, G: 0.15}\n"
    )


def load_config(ask: bool = True) -> dict:
    """config.yaml을 읽는다. 없으면 만들고, 처음 한 번만 API 키를 묻는다."""
    import yaml

    if not CONFIG_PATH.exists():
        key = ""
        if ask and sys.stdin and sys.stdin.isatty():
            print("=" * 60)
            print("처음 실행입니다. 설정 파일(config.yaml)을 자동으로 만듭니다.")
            try:
                key = input("NCBI API 키가 있으면 붙여넣고, 없으면 엔터: ").strip()
            except EOFError:
                key = ""
            key = "".join(ch for ch in key if ch.isalnum())
            print("→ API 키 저장됨 (초당 10회 요청)" if key else "→ 키 없이 진행 (초당 3회 요청)")
            print("=" * 60)
        CONFIG_PATH.write_text(_default_config_text(key), encoding="utf-8")

    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    cfg.setdefault("ncbi_email", "youknow@lghnh.com")
    cfg["ncbi_api_key"] = str(cfg.get("ncbi_api_key") or "").strip()
    w = dict(DEFAULT_WEIGHTS)
    w.update({k: float(v) for k, v in (cfg.get("weights") or {}).items() if k in w})
    cfg["weights"] = w
    return cfg


def ncbi_rate(cfg: dict) -> float:
    return 10.0 if cfg.get("ncbi_api_key") else 3.0


# ---------------------------------------------------------------- keywords
def load_keywords() -> dict:
    return json.loads(KEYWORDS_PATH.read_text(encoding="utf-8"))


def load_focus() -> dict:
    """중점 탐색 축. 각 축은 core 대신 완성된 PubMed 식(query)을 가질 수 있다."""
    if not FOCUS_PATH.exists():
        return {}
    return {k: v for k, v in json.loads(FOCUS_PATH.read_text(encoding="utf-8")).items() if not k.startswith("_")}


def load_all_keywords() -> dict:
    """기본 8개 효능 + 중점 탐색 축."""
    kw = load_keywords()
    kw.update(load_focus())
    return kw


def load_exclude() -> tuple[set[str], list[str]]:
    """제외 목록: 정확 일치 이름 set, 're:' 로 시작하는 정규식 list."""
    names, patterns = set(), []
    if EXCLUDE_PATH.exists():
        for line in EXCLUDE_PATH.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            if line.startswith("re:"):
                patterns.append(line[3:].strip())
            else:
                names.add(norm_inci(line))
    return names, patterns


def norm_inci(s) -> str:
    if s is None:
        return ""
    s = str(s).replace(" ", " ").strip().lower()
    return " ".join(s.split())


# ---------------------------------------------------------------- DB
SCHEMA = """
CREATE TABLE IF NOT EXISTS ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE,                -- 병합 키(정규화 INCI 또는 ko:/cas:)
    name_ko TEXT,
    inci TEXT,
    cas TEXT,
    cosing_function TEXT,
    is_notified INTEGER DEFAULT 0,
    notified_effect TEXT,
    notified_dose TEXT,
    restricted INTEGER DEFAULT 0,
    excluded INTEGER DEFAULT 0,     -- 일반어 성분(검색 제외)
    priority INTEGER DEFAULT 0      -- 파일럿 선정 순서용
);
CREATE TABLE IF NOT EXISTS synonyms (
    ingredient_id INTEGER,
    synonym TEXT,
    source TEXT,
    UNIQUE(ingredient_id, synonym)
);
CREATE TABLE IF NOT EXISTS pubchem_done (
    ingredient_id INTEGER PRIMARY KEY,
    status TEXT
);
CREATE TABLE IF NOT EXISTS hits (
    ingredient_id INTEGER,
    effect TEXT,
    count INTEGER,
    recent_count INTEGER,           -- 최근 5년 건수(count>200일 때 정확한 R 계산용)
    pmids TEXT,                     -- 콤마 구분 최대 200개
    query TEXT,                     -- 검색식(바뀌면 재수집)
    fetched_at TEXT,
    PRIMARY KEY (ingredient_id, effect)
);
CREATE TABLE IF NOT EXISTS papers (
    pmid TEXT PRIMARY KEY,
    year INTEGER,
    pub_types TEXT,
    mesh TEXT,
    title TEXT,
    abstract TEXT
);
CREATE TABLE IF NOT EXISTS scores (
    ingredient_id INTEGER,
    effect TEXT,
    V REAL, E REAL, R REAL, M REAL, G REAL,
    S REAL, D REAL,
    count INTEGER,
    insufficient INTEGER,
    has_rct INTEGER, has_human INTEGER,
    mech TEXT,                      -- JSON {키워드: 논문 수}
    top_pmids TEXT,
    PRIMARY KEY (ingredient_id, effect)
);
"""


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    try:  # seed(기본 목록) / autophagy(오토파지 추가) / library(화장품 단일 성분 라이브러리)
        con.execute("ALTER TABLE ingredients ADD COLUMN origin TEXT DEFAULT 'seed'")
    except sqlite3.OperationalError:
        pass
    return con


# ---------------------------------------------------------------- 실행 옵션
def is_pilot() -> bool:
    return "--pilot" in sys.argv or os.environ.get("CE_PILOT") == "1"


def pilot_ingredient_ids(con) -> list[int]:
    rows = con.execute(
        "SELECT id FROM ingredients WHERE excluded=0 "
        "ORDER BY is_notified DESC, priority DESC, id LIMIT ?",
        (PILOT_N_INGREDIENTS,),
    ).fetchall()
    return [r[0] for r in rows]


# ---------------------------------------------------------------- 속도 제한 / 재시도
class RateLimiter:
    def __init__(self, per_second: float):
        self.interval = 1.0 / per_second * 1.12  # 한도보다 ~10% 여유(429 방지)
        self._last = 0.0

    def wait(self):
        now = time.monotonic()
        delay = self._last + self.interval - now
        if delay > 0:
            time.sleep(delay)
        self._last = time.monotonic()


def with_backoff(fn, *, tries: int = 6, base: float = 1.5, what: str = "요청", retry_on=(Exception,), giveup=lambda e: False):
    """실패 시 지수 백오프(1.5s, 3s, 6s, ...)로 재시도."""
    for attempt in range(tries):
        try:
            return fn()
        except retry_on as e:  # noqa: PERF203
            if giveup(e) or attempt == tries - 1:
                raise
            wait = base * (2 ** attempt) + random.uniform(0, 0.5)
            print(f"\n  ! {what} 실패({type(e).__name__}: {str(e)[:80]}) → {wait:.0f}초 후 재시도 ({attempt + 1}/{tries - 1})")
            time.sleep(wait)


# ---------------------------------------------------------------- 진행률
def fmt_duration(sec: float) -> str:
    sec = int(max(0, sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    if h:
        return f"{h}시간 {m:02d}분"
    if m:
        return f"{m}분 {s:02d}초"
    return f"{s}초"


class Progress:
    """한 줄 진행률: [ 42.0%] 420/1000 | 남은 시간 ~ 12분 | 현재 항목"""

    def __init__(self, total: int, done: int = 0, label: str = ""):
        self.total = max(total, 1)
        self.done = done
        self.start_done = done
        self.t0 = time.monotonic()
        self.label = label
        self._last_print = 0.0

    def step(self, n: int = 1, note: str = ""):
        self.done += n
        now = time.monotonic()
        if now - self._last_print < 0.25 and self.done < self.total:
            return
        self._last_print = now
        pct = 100.0 * self.done / self.total
        made = self.done - self.start_done
        elapsed = now - self.t0
        if made > 0 and elapsed > 1:
            eta = elapsed / made * (self.total - self.done)
            eta_s = f"남은 시간 ~ {fmt_duration(eta)}"
        else:
            eta_s = "남은 시간 계산 중"
        note = (note[:38] + "…") if len(note) > 39 else note
        line = f"\r  {self.label}[{pct:5.1f}%] {self.done}/{self.total} | {eta_s} | {note}"
        sys.stdout.write(line.ljust(110)[:140])
        sys.stdout.flush()

    def finish(self):
        sys.stdout.write("\n")
        sys.stdout.flush()
