"""Tests for safe, idempotent SQLite-to-PostgreSQL/SQLite migration tooling."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, inspect  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from migrations.sqlite_to_postgres import (  # noqa: E402
    MIGRATION_TABLES,
    main as migration_cli_main,
    reset_postgres_sequences,
    run_migration,
)
from models import (  # noqa: E402
    CivicPoint,
    Complaint,
    ComplaintImage,
    ComplaintStatusHistory,
    Department,
    PointTransaction,
    User,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MigrationToolTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.real_db = PROJECT_ROOT / "civic_guard.db"
        self.target_db = Path(self.tmp_dir.name) / "target_test.db"
        self.target_url = f"sqlite:///{self.target_db.as_posix()}"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_dry_run_makes_zero_writes_and_preserves_source(self):
        before_hash = _sha256(self.real_db)
        report = run_migration(source_path=self.real_db, target_url=self.target_url, execute=False)

        self.assertEqual(report["mode"], "DRY-RUN")
        # Target database file must remain empty/unwritten in dry-run
        if self.target_db.exists():
            eng = create_engine(self.target_url)
            try:
                self.assertEqual(inspect(eng).get_table_names(), [])
            finally:
                eng.dispose()

        self.assertEqual(report["tables"]["users"]["source_count"], 2)
        self.assertEqual(report["tables"]["users"]["inserted"], 2)
        self.assertEqual(report["tables"]["users"]["target_after"], 0)
        self.assertEqual(_sha256(self.real_db), before_hash)

    def test_execute_requires_explicit_confirmation(self):
        with patch("builtins.input", return_value="no"):
            exit_code = migration_cli_main([
                "--source", str(self.real_db),
                "--target", self.target_url,
                "--execute",
            ])
        self.assertEqual(exit_code, 1)

    def test_full_migration_and_idempotency_against_temp_target(self):
        before_hash = _sha256(self.real_db)

        # First execution
        report1 = run_migration(source_path=self.real_db, target_url=self.target_url, execute=True)
        self.assertEqual(report1["mode"], "EXECUTE")
        self.assertTrue(report1["integrity"]["passed"], report1["integrity"])
        self.assertEqual(sum(report1["failed"].values()), 0)

        # Verify source counts match target_after across all 12 tables
        for tbl in MIGRATION_TABLES:
            self.assertEqual(
                report1["tables"][tbl]["target_after"],
                report1["tables"][tbl]["source_count"],
                f"Count mismatch on {tbl}",
            )

        # Re-run (idempotency check) -> 0 inserted, all skipped, 0 failed, counts unchanged
        report2 = run_migration(source_path=self.real_db, target_url=self.target_url, execute=True)
        for tbl in MIGRATION_TABLES:
            self.assertEqual(report2["tables"][tbl]["inserted"], 0, f"Duplicate insert on {tbl}")
            self.assertEqual(report2["tables"][tbl]["skipped"], report2["tables"][tbl]["source_count"])
            self.assertEqual(report2["tables"][tbl]["target_after"], report2["tables"][tbl]["source_count"])

        # Verify preserved password hashes, images, status history, and civic points
        src_conn = sqlite3.connect(f"file:{self.real_db.as_posix()}?mode=ro", uri=True)
        src_conn.row_factory = sqlite3.Row
        eng = create_engine(self.target_url)
        try:
            with Session(eng) as s:
                src_users = {r["email"]: dict(r) for r in src_conn.execute("SELECT * FROM users").fetchall()}
                for u in s.query(User).all():
                    self.assertEqual(u.password_hash, src_users[u.email]["password_hash"])
                    self.assertEqual(u.created_at.isoformat()[:19], str(src_users[u.email]["created_at"]).replace(" ", "T")[:19])

                self.assertEqual(s.query(Department).count(), 6)
                self.assertEqual(s.query(Complaint).count(), 1)
                self.assertEqual(s.query(ComplaintImage).count(), 1)
                self.assertEqual(s.query(ComplaintStatusHistory).count(), 1)
                self.assertEqual(s.query(PointTransaction).count(), 1)
                src_pts = sum(r["total_points"] for r in src_conn.execute("SELECT total_points FROM civic_points").fetchall())
                tgt_pts = sum(cp.total_points for cp in s.query(CivicPoint).all())
                self.assertEqual(tgt_pts, src_pts)
        finally:
            src_conn.close()
            eng.dispose()

        # Source DB untouched
        self.assertEqual(_sha256(self.real_db), before_hash)

    def test_partial_migration_recovery_is_idempotent(self):
        # Simulate partial prior migration where only users & departments already exist in target
        partial_url = f"sqlite:///{(Path(self.tmp_dir.name) / 'partial.db').as_posix()}"
        eng = create_engine(partial_url)
        try:
            from database import db
            db.Model.metadata.create_all(eng)
            src_conn = sqlite3.connect(f"file:{self.real_db.as_posix()}?mode=ro", uri=True)
            src_conn.row_factory = sqlite3.Row
            with Session(eng) as s:
                for u in src_conn.execute("SELECT * FROM users").fetchall():
                    s.add(User(
                        full_name=u["full_name"],
                        email=u["email"],
                        password_hash=u["password_hash"],
                        role=u["role"],
                    ))
                for d in src_conn.execute("SELECT * FROM departments").fetchall():
                    s.add(Department(name=d["name"], description=d["description"], contact_email=d["contact_email"]))
                s.commit()
            src_conn.close()
        finally:
            eng.dispose()

        # Resume migration on partially migrated target
        report = run_migration(source_path=self.real_db, target_url=partial_url, execute=True)
        self.assertTrue(report["integrity"]["passed"])
        self.assertEqual(report["tables"]["users"]["skipped"], 2)
        self.assertEqual(report["tables"]["users"]["inserted"], 0)
        self.assertEqual(report["tables"]["departments"]["skipped"], 6)
        self.assertEqual(report["tables"]["complaints"]["inserted"], 1)
        self.assertEqual(report["tables"]["point_transactions"]["inserted"], 1)

    def test_failed_records_are_explicitly_reported_never_silently_skipped(self):
        # Copy real DB to a temp corrupt source and inject an orphan complaint (invalid user_id)
        corrupt_src = Path(self.tmp_dir.name) / "corrupt_src.db"
        corrupt_src.write_bytes(self.real_db.read_bytes())
        conn = sqlite3.connect(corrupt_src)
        conn.execute(
            "INSERT INTO complaints (reference_id, user_id, title, category, description, latitude, longitude, status, is_duplicate, created_at, updated_at) "
            "VALUES ('CG-2026-9999', 99999, 'Orphan test', 'Water leakage', 'Invalid FK test row', 13.0, 80.2, 'Submitted', 0, '2026-12-18 10:00:00', '2026-12-18 10:00:00')"
        )
        conn.commit()
        conn.close()

        report = run_migration(source_path=corrupt_src, target_url=self.target_url, execute=True)
        self.assertEqual(report["failed"]["complaints"], 1)
        self.assertEqual(len(report["errors"]), 1)
        self.assertIn("Unmapped complaint user_id=99999", report["errors"][0]["error"])

    def test_postgres_sequence_reset_execution(self):
        executed_sql = []

        class FakeConn:
            def execute(self, stmt, params=None):
                executed_sql.append((str(stmt), params))
                class FakeRow:
                    def fetchone(self):
                        return (42,)
                return FakeRow()

        class FakePostgresEngine:
            class dialect:
                name = "postgresql"

            @contextmanager
            def begin(self):
                yield FakeConn()

        res = reset_postgres_sequences(FakePostgresEngine())
        self.assertEqual(len(res), len(MIGRATION_TABLES))
        for item, (sql_text, params) in zip(res, executed_sql):
            self.assertIn("pg_get_serial_sequence", sql_text)
            self.assertIn("setval", sql_text)
            self.assertEqual(params["tbl"], item["table"])
            self.assertEqual(item["sequence_value"], 42)


if __name__ == "__main__":
    unittest.main()
