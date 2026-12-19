"""SQLite 실행 레지스트리 (기획안 10.1 테이블 7종).

설계 전제: 모든 행은 run_id 를 가진다. 두 번째 실행이 첫 번째를 덮는 사고를 이 컬럼 하나로 막는다.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 실행 레지스트리 (기획안 8.1)
CREATE TABLE IF NOT EXISTS runs (
    run_id        TEXT PRIMARY KEY,
    project_id    TEXT NOT NULL,
    protocol_sha  TEXT NOT NULL,
    protocol_yaml TEXT NOT NULL,            -- 당시 설정 전문 스냅샷
    code_commit   TEXT,
    env_lock      TEXT,
    inputs_sha    TEXT,
    status        TEXT NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued','running','done','failed')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    note          TEXT
);

-- 리뷰 게이트 승인 이력 (모듈 2 타겟 확정, 모듈 5 최종 해석)
CREATE TABLE IF NOT EXISTS gate_approvals (
    run_id     TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    gate       TEXT NOT NULL CHECK (gate IN ('m2_targets','m5_interpretation')),
    approver   TEXT NOT NULL,
    approved_at TEXT NOT NULL DEFAULT (datetime('now')),
    comment    TEXT,
    PRIMARY KEY (run_id, gate)
);

CREATE TABLE IF NOT EXISTS targets (
    run_id      TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    uniprot     TEXT NOT NULL,
    pdb_id      TEXT NOT NULL,
    label       TEXT,
    resolution  REAL,
    site_json   TEXT,
    redock_rmsd REAL,
    verified    INTEGER NOT NULL DEFAULT 0,   -- 0=미검증/실패, 1=통과
    verdict     TEXT CHECK (verdict IN ('pass','warn','fail','not_run')),
    PRIMARY KEY (run_id, uniprot, pdb_id)
);

CREATE TABLE IF NOT EXISTS compounds (
    run_id       TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    cmpd_id      TEXT NOT NULL,              -- 정규화 ID
    source_id    TEXT NOT NULL,              -- 원본 CSV의 ID (전건 보존)
    smiles_raw   TEXT,
    smiles_clean TEXT,
    inchikey     TEXT,
    dockable     INTEGER NOT NULL DEFAULT 0,
    reason       TEXT,                       -- 제외 사유
    representative_of TEXT,                  -- 중복 제거 시 대표 cmpd_id
    PRIMARY KEY (run_id, cmpd_id)
);
CREATE INDEX IF NOT EXISTS idx_compounds_inchikey ON compounds(run_id, inchikey);

CREATE TABLE IF NOT EXISTS docking (
    run_id    TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    target    TEXT NOT NULL,
    cmpd_id   TEXT NOT NULL,
    rep       INTEGER NOT NULL,
    pose      INTEGER NOT NULL DEFAULT 1,
    affinity  REAL,
    rmsd_lb   REAL,
    rmsd_ub   REAL,
    seed      INTEGER,
    pose_path TEXT,
    engine    TEXT,
    PRIMARY KEY (run_id, target, cmpd_id, rep, pose)
);
CREATE INDEX IF NOT EXISTS idx_docking_affinity ON docking(run_id, target, affinity);

CREATE TABLE IF NOT EXISTS admet (
    run_id      TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    cmpd_id     TEXT NOT NULL,
    endpoint    TEXT NOT NULL,
    value       REAL,
    value_text  TEXT,
    unit        TEXT,
    source_tool TEXT NOT NULL,
    confidence  TEXT CHECK (confidence IN ('high','medium','low_confidence')),
    accessed_at TEXT,                        -- 외부 서비스는 접속일자를 남긴다
    PRIMARY KEY (run_id, cmpd_id, endpoint, source_tool)
);

CREATE TABLE IF NOT EXISTS scores (
    run_id       TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    cmpd_id      TEXT NOT NULL,
    z_affinity   REAL,
    admet_score  REAL,
    druglike_score REAL,
    novelty_score  REAL,
    confidence_factor REAL,
    priority     REAL,
    tier         TEXT,                       -- primary / demoted
    flags        TEXT,
    PRIMARY KEY (run_id, cmpd_id)
);

CREATE TABLE IF NOT EXISTS evidence (
    run_id   TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    edge_id  TEXT NOT NULL,
    source   TEXT NOT NULL,
    target   TEXT NOT NULL,
    relation TEXT NOT NULL
             CHECK (relation IN ('activation','inhibition','binding','expression','unknown')),
    pmid     TEXT,
    quote    TEXT,
    verified INTEGER NOT NULL DEFAULT 0,     -- PMID API 재조회로 실재 확인했는가
    approver TEXT,
    PRIMARY KEY (run_id, edge_id)
);

-- L4/L5 검증 루프: 습식 실험 결과가 다음 과제의 가중치 조정 근거가 된다 (기획안 12.1)
CREATE TABLE IF NOT EXISTS validation (
    run_id    TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    level     TEXT NOT NULL CHECK (level IN ('L1','L2','L3','L4','L5')),
    subject   TEXT NOT NULL,                 -- target PDB 또는 cmpd_id
    metric    TEXT NOT NULL,
    value     REAL,
    passed    INTEGER,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    note      TEXT,
    PRIMARY KEY (run_id, level, subject, metric)
);
"""


@contextmanager
def connect(db_path: str | Path, *, init: bool = True):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        if init:
            init_db(conn)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )


def upsert(conn: sqlite3.Connection, table: str, row: dict[str, Any]) -> None:
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    conn.execute(
        f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({marks})",  # noqa: S608 - table은 내부 상수
        tuple(row.values()),
    )


def insert_many(conn: sqlite3.Connection, table: str, rows: Sequence[dict[str, Any]]) -> int:
    if not rows:
        return 0
    cols = list(rows[0])
    marks = ", ".join("?" for _ in cols)
    conn.executemany(
        f"INSERT OR REPLACE INTO {table} ({', '.join(cols)}) VALUES ({marks})",  # noqa: S608
        [tuple(r[c] for c in cols) for r in rows],
    )
    return len(rows)


def fetch(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
    return conn.execute(sql, tuple(params)).fetchall()
