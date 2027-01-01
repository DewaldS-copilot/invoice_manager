from __future__ import annotations

import os
import unittest
from pathlib import Path

import psycopg
from uuid import uuid4


class PostgreSQLImportTests(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("BASSIT_TEST_DSN"),
        "set BASSIT_TEST_DSN to a disposable PostgreSQL database",
    )
    def test_migrations_execute_and_rollback_in_disposable_database(self) -> None:
        dsn = os.environ["BASSIT_TEST_DSN"]
        migrations_dir = Path(__file__).resolve().parents[2] / "migrations"
        with psycopg.connect(dsn) as connection:
            connection.execute("BEGIN")
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database()")
                database_name = cursor.fetchone()[0]
                self.assertNotEqual(database_name, "srd_data")
                cursor.execute("CREATE SCHEMA IF NOT EXISTS dbo")
                for migration_path in sorted(migrations_dir.glob("*.sql")):
                    cursor.execute(migration_path.read_text(encoding="utf-8"))

                run_id = uuid4()
                file_id = uuid4()
                row_id = uuid4()
                cursor.execute(
                    """
                    INSERT INTO dbo.import_run (run_id, mode, source_root, status)
                    VALUES (%s, 'apply', 'fixture', 'running')
                    """,
                    (run_id,),
                )
                cursor.execute(
                    """
                    INSERT INTO dbo.source_file (
                        source_file_id, relative_path, content_hash, byte_size,
                        extension, detected_type, outcome
                    ) VALUES (%s, 'fixture.db', %s, 1, '.db', 'paradox_table', 'staged')
                    """,
                    (file_id, "a" * 64),
                )
                cursor.execute(
                    """
                    INSERT INTO dbo.source_row_version (
                        source_row_version_id, source_file_id, table_name,
                        row_locator, payload, row_fingerprint
                    ) VALUES (%s, %s, 'fixture', 'record:1', '{}'::jsonb, %s)
                    """,
                    (row_id, file_id, "b" * 64),
                )
                with connection.transaction():
                    with self.assertRaises(psycopg.errors.UniqueViolation):
                        cursor.execute(
                            """
                            INSERT INTO dbo.source_row_version (
                                source_row_version_id, source_file_id, table_name,
                                row_locator, payload, row_fingerprint
                            ) VALUES (%s, %s, 'fixture', 'record:1', '{}'::jsonb, %s)
                            """,
                            (uuid4(), file_id, "c" * 64),
                        )
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT count(*) FROM dbo.source_row_version WHERE source_row_version_id = %s",
                    (row_id,),
                )
                self.assertEqual(cursor.fetchone()[0], 1)
                cursor.execute("SELECT to_regclass(%s)", ("dbo.import_run",))
                self.assertIsNotNone(cursor.fetchone()[0])
            connection.rollback()
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass(%s)", ("dbo.import_run",))
                self.assertIsNone(cursor.fetchone()[0])


if __name__ == "__main__":
    unittest.main()