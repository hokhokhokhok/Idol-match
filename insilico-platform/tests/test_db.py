import sqlite3

import pytest

from common import db


def test_schema_creates_all_tables(tmp_path):
    with db.connect(tmp_path / "p.db") as conn:
        names = {r["name"] for r in db.fetch(conn, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"runs", "targets", "compounds", "docking", "admet", "scores", "evidence",
            "gate_approvals", "validation"} <= names


def test_run_id_foreign_key_is_enforced(tmp_path):
    with pytest.raises(sqlite3.IntegrityError):
        with db.connect(tmp_path / "p.db") as conn:
            db.upsert(conn, "compounds", {"run_id": "nope", "cmpd_id": "c1", "source_id": "c1"})


def test_second_run_does_not_overwrite_first(tmp_path):
    with db.connect(tmp_path / "p.db") as conn:
        for rid in ("R1", "R2"):
            db.upsert(conn, "runs", {"run_id": rid, "project_id": "P",
                                     "protocol_yaml": "{}", "protocol_sha": "deadbeef"})
            db.upsert(conn, "compounds",
                      {"run_id": rid, "cmpd_id": "caffeine", "source_id": "Caffeine", "dockable": 1})
        rows = db.fetch(conn, "SELECT run_id FROM compounds WHERE cmpd_id = 'caffeine'")
    assert {r["run_id"] for r in rows} == {"R1", "R2"}


def test_bad_status_rejected(tmp_path):
    with pytest.raises(sqlite3.IntegrityError):
        with db.connect(tmp_path / "p.db") as conn:
            db.upsert(conn, "runs", {"run_id": "R", "project_id": "P", "protocol_yaml": "{}",
                                     "protocol_sha": "deadbeef", "status": "almost_done"})
