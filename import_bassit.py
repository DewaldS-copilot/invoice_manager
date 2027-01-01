from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator, Sequence
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg
from psycopg.types.json import Jsonb
import probe_source_data as source_probe


PARADOX_COMPANION_SUFFIX = re.compile(r"\.(?:px|xg\d+|yg\d+|mb|val)$", re.IGNORECASE)


@dataclass
class SourceFile:
    path: Path
    relative_path: str
    content_hash: str | None
    byte_size: int
    extension: str
    detected_type: str
    table_family: str | None
    filesystem_modified_at: str | None
    outcome: str
    issue: str | None = None
    row_count: int = 0
    issue_count: int = 0
    field_schema: list[dict[str, object]] = field(default_factory=list)


def _table_family_key(path: Path, source_root: Path) -> tuple[str, str]:
    relative_parent = path.parent.relative_to(source_root).as_posix().casefold()
    return relative_parent, path.stem.casefold()


def _table_family_name(path: Path, source_root: Path) -> str:
    relative_parent = path.parent.relative_to(source_root).as_posix()
    if relative_parent == ".":
        return path.stem
    return f"{relative_parent}/{path.stem}"


def inventory_source_files(source_dir: Path) -> list[SourceFile]:
    source_root = source_dir.resolve(strict=True)
    if not source_root.is_dir():
        raise ValueError(f"source directory is not a directory: {source_root}")

    paths = sorted(
        (path for path in source_root.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(source_root).as_posix().casefold(),
    )
    table_families = {
        _table_family_key(path, source_root)
        for path in paths
        if path.suffix.casefold() == ".db"
    }
    inventory: list[SourceFile] = []

    for path in paths:
        relative_path = path.relative_to(source_root).as_posix()
        extension = path.suffix.casefold()
        family_key = _table_family_key(path, source_root)
        table_family = (
            _table_family_name(path, source_root)
            if extension == ".db"
            else None
        )
        try:
            file_stat = path.stat()
            content_hash = hashlib.sha256()
            with path.open("rb") as source_stream:
                for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
                    content_hash.update(chunk)
            byte_size = file_stat.st_size
            modified_at = datetime.fromtimestamp(
                file_stat.st_mtime, tz=timezone.utc
            ).isoformat()
            digest = content_hash.hexdigest()
            issue = None
            outcome = "staged"

            if extension == ".db":
                detected_type = "paradox_table_candidate"
            elif extension == ".dbf":
                detected_type = "dbf_table_candidate"
            elif PARADOX_COMPANION_SUFFIX.fullmatch(extension) and family_key in table_families:
                detected_type = "paradox_companion"
                table_family = _table_family_name(path, source_root)
                outcome = "excluded_companion"
            elif extension == ".pdf":
                detected_type = "pdf_document"
                outcome = "archived_document"
            elif extension in {".jpg", ".jpeg"}:
                detected_type = "image_document"
                outcome = "archived_document"
            elif extension in {".txt", ".bat"} or not extension:
                detected_type = "text_or_operator_file"
                outcome = "archived_document"
            else:
                detected_type = "unsupported_file"
                outcome = "unsupported"
        except OSError as error:
            byte_size = 0
            modified_at = None
            digest = None
            detected_type = "unreadable_file"
            outcome = "failed"
            issue = f"read failed: {type(error).__name__}"

        inventory.append(
            SourceFile(
                path=path,
                relative_path=relative_path,
                content_hash=digest,
                byte_size=byte_size,
                extension=extension,
                detected_type=detected_type,
                table_family=table_family,
                filesystem_modified_at=modified_at,
                outcome=outcome,
                issue=issue,
            )
        )

    return inventory


def decode_dbf_rows(
    path: Path, table_name: str | None = None
) -> tuple[list[str], list[dict[str, object]]]:
    table = source_probe.parse_dbf(path, source_probe.read_fully(path))
    field_names = [field.name for field in table.fields]
    logical_table_name = table_name or path.stem
    rows = [
        {
            "table_name": logical_table_name,
            "row_locator": f"record:{record_number}",
            "payload": dict(zip(field_names, values, strict=True)),
        }
        for record_number, values in zip(
            table.record_numbers, table.records, strict=True
        )
    ]
    return field_names, rows


def normalize_paradox_value(value: object) -> object:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        if not math.isfinite(value):
            return {"$non_finite_numeric": repr(value).lower()}
        return format(Decimal(str(value)), "f")
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"$binary_base64": base64.b64encode(bytes(value)).decode("ascii")}
    raise TypeError(f"unsupported Paradox value type: {type(value).__name__}")


def decode_paradox_field(table: object, record: object, field_name: str) -> object:
    try:
        return normalize_paradox_value(record[field_name])
    except UnicodeDecodeError:
        field = table.fields[field_name]
        original_encoding = getattr(field, "encoding", None)
        if original_encoding is None:
            raise
        field.encoding = "latin-1"
        try:
            value = normalize_paradox_value(record[field_name])
        finally:
            field.encoding = original_encoding
        return {"$text_latin1_fallback": value}


@contextmanager
def open_paradox_table(
    path: Path, table_name: str | None = None
) -> Iterator[tuple[list[str], Iterator[dict[str, object]]]]:
    if path.stat().st_size == 0:
        yield [], iter(())
        return
    if source_probe.ParadoxTable is None:
        raise RuntimeError("pypxlib is required to read Paradox tables")

    with source_probe.ParadoxTable(
        str(path), encoding=source_probe.PARADOX_ENCODING
    ) as table:
        field_names = list(table.fields)
        logical_table_name = table_name or path.stem

        def rows() -> Iterator[dict[str, object]]:
            for record_number, record in enumerate(table, start=1):
                yield {
                    "table_name": logical_table_name,
                    "row_locator": f"record:{record_number}",
                    "payload": {
                        field_name: decode_paradox_field(table, record, field_name)
                        for field_name in field_names
                    },
                }

        yield field_names, rows()


def describe_paradox_fields(path: Path) -> list[dict[str, object]]:
    if path.stat().st_size == 0:
        return []
    if source_probe.ParadoxTable is None:
        raise RuntimeError("pypxlib is required to read Paradox tables")
    with source_probe.ParadoxTable(
        str(path), encoding=source_probe.PARADOX_ENCODING
    ) as table:
        return [
            {
                "name": field_name,
                "type": type(field).__name__,
                "paradox_type": int(field.type),
            }
            for field_name, field in table.fields.items()
        ]


def describe_dbf_fields(path: Path) -> list[dict[str, object]]:
    table = source_probe.parse_dbf(path, source_probe.read_fully(path))
    return [
        {
            "name": field.name,
            "type": field.kind,
            "length": field.length,
            "decimals": field.decimals,
        }
        for field in table.fields
    ]


def _source_file_id(cursor: psycopg.Cursor, item: SourceFile) -> tuple[object, str | None]:
    if item.content_hash is not None:
        cursor.execute(
            """
            SELECT source_file_id, outcome
            FROM dbo.source_file
            WHERE relative_path = %s AND content_hash = %s
            """,
            (item.relative_path, item.content_hash),
        )
        existing = cursor.fetchone()
        if existing is not None:
            return existing[0], existing[1]

    source_file_id = uuid4()
    modified_at = (
        datetime.fromisoformat(item.filesystem_modified_at)
        if item.filesystem_modified_at
        else None
    )
    cursor.execute(
        """
        INSERT INTO dbo.source_file (
            source_file_id, relative_path, content_hash, byte_size, extension,
            detected_type, table_family, filesystem_modified_at, outcome
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            source_file_id,
            item.relative_path,
            item.content_hash,
            item.byte_size,
            item.extension,
            item.detected_type,
            item.table_family,
            modified_at,
            item.outcome,
        ),
    )
    return source_file_id, None


def persistent_source_outcome(
    run_outcome: str, previous_outcome: str | None
) -> str:
    if run_outcome == "unchanged" and previous_outcome:
        return previous_outcome
    return run_outcome


def _record_table_mapping(
    cursor: psycopg.Cursor,
    table_name: str,
    field_schema: list[dict[str, object]],
) -> str:
    cursor.execute(
        """
        INSERT INTO dbo.source_table_mapping (
            source_table, scope, source_field_schema
        ) VALUES (%s, 'unresolved', %s)
        ON CONFLICT (source_table) DO UPDATE
        SET source_field_schema = EXCLUDED.source_field_schema
        WHERE dbo.source_table_mapping.scope = 'unresolved'
        RETURNING scope
        """,
        (table_name, Jsonb(field_schema)),
    )
    result = cursor.fetchone()
    if result is not None:
        return result[0]
    cursor.execute(
        "SELECT scope FROM dbo.source_table_mapping WHERE source_table = %s",
        (table_name,),
    )
    return cursor.fetchone()[0]


def _insert_row_batch(
    cursor: psycopg.Cursor,
    source_file_id: object,
    run_id: object,
    table_name: str,
    rows: list[dict[str, object]],
) -> int:
    row_values = []
    issue_values = []
    for row in rows:
        locator = str(row["row_locator"])
        payload = row["payload"]
        payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        row_fingerprint = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        row_id = uuid5(
            NAMESPACE_URL,
            f"bassit:{source_file_id}:{table_name}:{locator}",
        )
        row_values.append(
            (
                row_id,
                source_file_id,
                table_name,
                locator,
                Jsonb(payload),
                row_fingerprint,
            )
        )
        issue_values.append(
            (
                uuid4(),
                run_id,
                source_file_id,
                row_id,
                "identity_ambiguity",
                "source table identity is unverified; raw row is staged for review",
            )
        )

    cursor.executemany(
        """
        INSERT INTO dbo.source_row_version (
            source_row_version_id, source_file_id, table_name, row_locator,
            payload, row_fingerprint
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (source_file_id, table_name, row_locator) DO NOTHING
        """,
        row_values,
    )
    cursor.executemany(
        """
        INSERT INTO dbo.import_issue (
            issue_id, run_id, source_file_id, source_row_version_id,
            category, safe_detail
        ) VALUES (%s, %s, %s, %s, %s, %s)
        """,
        issue_values,
    )
    return len(rows)


def _persist_rows(
    cursor: psycopg.Cursor,
    source_file_id: object,
    run_id: object,
    table_name: str,
    rows: Iterator[dict[str, object]],
    row_count: list[int],
) -> None:
    batch: list[dict[str, object]] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= 500:
            row_count[0] += _insert_row_batch(
                cursor, source_file_id, run_id, table_name, batch
            )
            batch.clear()
    if batch:
        row_count[0] += _insert_row_batch(
            cursor, source_file_id, run_id, table_name, batch
        )


def stage_source_collection(
    credentials: dict[str, str],
    source_root: Path,
    inventory: list[SourceFile],
    run_id: str,
) -> dict[str, int]:
    preflight_database(credentials, "srd_server", "srd_data", "dbo")
    total_rows = 0
    total_issues = 0
    file_failures = 0
    connection = psycopg.connect(
        host=credentials["server"],
        dbname=credentials["database"],
        user=credentials["username"],
        password=credentials["password"],
        port=int(credentials["port"]),
        connect_timeout=5,
    )
    try:
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO dbo.import_run (run_id, mode, source_root, status)
                    VALUES (%s, 'apply', %s, 'running')
                    """,
                    (run_id, str(source_root)),
                )

                for item in inventory:
                    source_file_id, previous_outcome = _source_file_id(cursor, item)
                    reusable_outcomes = {
                        "excluded_companion", "archived_document",
                    }
                    if previous_outcome in reusable_outcomes:
                        item.outcome = "unchanged"
                    elif previous_outcome == "review":
                        item.outcome = "unchanged"
                        if item.extension in {".db", ".dbf"}:
                            cursor.execute(
                                "SELECT count(*) FROM dbo.source_row_version WHERE source_file_id = %s",
                                (source_file_id,),
                            )
                            item.row_count = cursor.fetchone()[0]
                            cursor.execute(
                                """
                                INSERT INTO dbo.import_issue (
                                    issue_id, run_id, source_file_id,
                                    category, safe_detail
                                ) VALUES (%s, %s, %s, 'schema_mismatch', %s)
                                """,
                                (
                                    uuid4(), run_id, source_file_id,
                                    f"{item.relative_path}: previously staged rows still require mapping review",
                                ),
                            )
                            item.issue = "previously staged rows still require mapping review"
                            item.issue_count = 1
                            total_rows += item.row_count
                            total_issues += 1
                    elif item.outcome in {"staged", "failed", "unsupported"}:
                        if item.extension in {".db", ".dbf"}:
                            table_name = item.table_family or item.path.stem
                            row_count = [0]
                            issue_count = 0
                            try:
                                if item.extension == ".dbf":
                                    field_schema = describe_dbf_fields(item.path)
                                    item.field_schema = field_schema
                                    _, decoded_rows = decode_dbf_rows(
                                        item.path, table_name
                                    )
                                else:
                                    field_schema = describe_paradox_fields(item.path)
                                    item.field_schema = field_schema

                                if field_schema:
                                    _record_table_mapping(
                                        cursor, table_name, field_schema
                                    )
                                    if item.extension == ".dbf":
                                        _persist_rows(
                                            cursor,
                                            source_file_id,
                                            run_id,
                                            table_name,
                                            iter(decoded_rows),
                                            row_count,
                                        )
                                    else:
                                        with open_paradox_table(
                                            item.path, table_name
                                        ) as (_, rows):
                                            _persist_rows(
                                                cursor,
                                                source_file_id,
                                                run_id,
                                                table_name,
                                                rows,
                                                row_count,
                                            )
                                    if row_count[0]:
                                        issue_count += row_count[0]
                                        item.outcome = "review"
                                    else:
                                        item.outcome = "review"
                                        cursor.execute(
                                            """
                                            INSERT INTO dbo.import_issue (
                                                issue_id, run_id, source_file_id,
                                                category, safe_detail
                                            ) VALUES (%s, %s, %s, 'schema_mismatch', %s)
                                            """,
                                            (
                                                uuid4(), run_id, source_file_id,
                                                f"{item.relative_path}: table opened with no rows",
                                            ),
                                        )
                                        issue_count += 1
                                else:
                                    item.outcome = "review"
                                    cursor.execute(
                                        """
                                        INSERT INTO dbo.import_issue (
                                            issue_id, run_id, source_file_id,
                                            category, safe_detail
                                        ) VALUES (%s, %s, %s, 'decode_failure', %s)
                                        """,
                                        (
                                            uuid4(), run_id, source_file_id,
                                            f"{item.relative_path}: empty table file",
                                        ),
                                    )
                                    issue_count += 1
                            except Exception as error:
                                item.outcome = "partial" if row_count[0] else "failed"
                                item.issue = f"decoder failure: {type(error).__name__}"
                                file_failures += 1
                                issue_count += 1
                                cursor.execute(
                                    """
                                    INSERT INTO dbo.import_issue (
                                        issue_id, run_id, source_file_id,
                                        category, safe_detail
                                    ) VALUES (%s, %s, %s, 'decode_failure', %s)
                                    """,
                                    (
                                        uuid4(), run_id, source_file_id,
                                        f"{item.relative_path}: {item.issue}",
                                    ),
                                )
                            item.row_count = row_count[0]
                            item.issue_count = issue_count
                            total_rows += row_count[0]
                            total_issues += issue_count
                        elif item.outcome in {"failed", "unsupported"}:
                            file_failures += item.outcome == "failed"
                            total_issues += 1
                            cursor.execute(
                                """
                                INSERT INTO dbo.import_issue (
                                    issue_id, run_id, source_file_id,
                                    category, safe_detail
                                ) VALUES (%s, %s, %s, %s, %s)
                                """,
                                (
                                    uuid4(), run_id, source_file_id,
                                    "unsupported_format" if item.outcome == "unsupported" else "decode_failure",
                                    f"{item.relative_path}: {item.detected_type}",
                                ),
                            )

                    cursor.execute(
                        """
                        UPDATE dbo.source_file
                        SET outcome = %s
                        WHERE source_file_id = %s
                        """,
                        (
                            persistent_source_outcome(item.outcome, previous_outcome),
                            source_file_id,
                        ),
                    )
                    cursor.execute(
                        """
                        INSERT INTO dbo.import_run_source_file (run_id, source_file_id, outcome)
                        VALUES (%s, %s, %s)
                        """,
                        (run_id, source_file_id, item.outcome),
                    )

                final_status = "completed_with_review" if total_issues else "completed"
                cursor.execute(
                    """
                    UPDATE dbo.import_run
                    SET finished_at = CURRENT_TIMESTAMP,
                        status = %s,
                        file_count = %s,
                        row_count = %s,
                        promoted_count = 0,
                        review_count = %s,
                        error_count = %s
                    WHERE run_id = %s
                    """,
                    (
                        final_status,
                        len(inventory),
                        total_rows,
                        total_issues,
                        file_failures,
                        run_id,
                    ),
                )
    except (OSError, psycopg.Error, RuntimeError):
        raise RuntimeError("source staging failed; the import transaction was rolled back") from None
    finally:
        connection.close()

    return {
        "file_count": len(inventory),
        "row_count": total_rows,
        "issue_count": total_issues,
        "error_count": file_failures,
    }


def analyze_source_collection(inventory: list[SourceFile]) -> dict[str, int]:
    total_rows = 0
    total_issues = 0
    file_failures = 0
    for item in inventory:
        if item.extension not in {".db", ".dbf"}:
            if item.outcome in {"failed", "unsupported"}:
                item.issue_count = 1
                total_issues += 1
                file_failures += item.outcome == "failed"
            continue

        table_name = item.table_family or item.path.stem
        item.row_count = 0
        item.issue_count = 0
        try:
            if item.extension == ".dbf":
                item.field_schema = describe_dbf_fields(item.path)
                _, rows = decode_dbf_rows(item.path, table_name)
                item.row_count = len(rows)
            else:
                item.field_schema = describe_paradox_fields(item.path)
                with open_paradox_table(item.path, table_name) as (fields, rows):
                    item.row_count = sum(1 for _ in rows)

            if not item.field_schema:
                item.outcome = "review"
                item.issue = "empty or zero-byte table file"
                item.issue_count = 1
            elif item.row_count == 0:
                item.outcome = "review"
                item.issue = "table decoded with no rows"
                item.issue_count = 1
            else:
                item.outcome = "review"
                item.issue = "source mapping and business identity require review"
                item.issue_count = item.row_count
        except Exception as error:
            item.outcome = "partial" if item.row_count else "failed"
            item.issue = f"decoder failure: {type(error).__name__}"
            item.issue_count = 1
            file_failures += 1
        total_rows += item.row_count
        total_issues += item.issue_count

    return {
        "file_count": len(inventory),
        "row_count": total_rows,
        "issue_count": total_issues,
        "error_count": file_failures,
    }


def load_credentials(path: Path) -> dict[str, str]:
    credentials: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        raise ValueError("credential file could not be read") from None

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        separator = "=" if "=" in stripped else ":" if ":" in stripped else None
        if separator is None:
            continue
        key, value = stripped.split(separator, 1)
        credentials[key.strip().lower()] = value.strip().strip('"').strip("'")

    required = {"server", "database", "username", "password", "port"}
    missing = sorted(required - credentials.keys())
    if missing:
        raise ValueError("credential file is missing required keys: " + ", ".join(missing))
    try:
        port = int(credentials["port"])
    except ValueError:
        raise ValueError("credential file port must be an integer") from None
    if not 1 <= port <= 65535:
        raise ValueError("credential file port is outside the valid range")
    credentials["port"] = str(port)
    return credentials


def preflight_database(
    credentials: dict[str, str], server: str, database: str, schema: str
) -> dict[str, object]:
    if server != "srd_server" or database != "srd_data" or schema != "dbo":
        raise ValueError("only the configured srd_server/srd_data/dbo target is allowed")
    if credentials["database"] != database:
        raise ValueError("credential database does not match the configured target")

    try:
        with psycopg.connect(
            host=credentials["server"],
            dbname=credentials["database"],
            user=credentials["username"],
            password=credentials["password"],
            port=int(credentials["port"]),
            connect_timeout=5,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT current_database(), current_user,
                           current_setting('server_version'),
                           has_schema_privilege(current_user, %s, 'USAGE'),
                           has_schema_privilege(current_user, %s, 'CREATE')
                    """,
                    (schema, schema),
                )
                database_name, role, version, has_usage, has_create = cursor.fetchone()
    except (psycopg.Error, OSError):
        raise RuntimeError("PostgreSQL target preflight failed") from None

    if database_name != database or not has_usage or not has_create:
        raise RuntimeError("PostgreSQL target or dbo privileges do not match the import requirements")
    return {
        "database": database_name,
        "role": role,
        "server_version": version,
        "schema": schema,
        "schema_usage": has_usage,
        "schema_create": has_create,
    }


def apply_migrations(
    credentials: dict[str, str], migrations_dir: Path, allow_writes: bool
) -> list[str]:
    if not allow_writes:
        raise ValueError("database migrations require explicit --apply")
    preflight_database(credentials, "srd_server", "srd_data", "dbo")

    applied: list[str] = []
    try:
        with psycopg.connect(
            host=credentials["server"],
            dbname=credentials["database"],
            user=credentials["username"],
            password=credentials["password"],
            port=int(credentials["port"]),
            connect_timeout=5,
        ) as connection:
            for migration_path in sorted(migrations_dir.glob("*.sql")):
                migration_id = migration_path.stem
                migration_sql = migration_path.read_text(encoding="utf-8")
                checksum = hashlib.sha256(migration_sql.encode("utf-8")).hexdigest()
                with connection.transaction():
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "SELECT to_regclass(%s)", ("dbo.import_migration",)
                        )
                        migration_table = cursor.fetchone()[0]
                        if migration_table is not None:
                            cursor.execute(
                                "SELECT checksum FROM dbo.import_migration WHERE migration_id = %s",
                                (migration_id,),
                            )
                            existing = cursor.fetchone()
                            if existing is not None:
                                if existing[0].strip() != checksum:
                                    raise RuntimeError(
                                        f"migration checksum changed: {migration_path.name}"
                                    )
                                continue

                        cursor.execute(migration_sql)
                        cursor.execute(
                            """
                            INSERT INTO dbo.import_migration (migration_id, checksum)
                            VALUES (%s, %s)
                            """,
                            (migration_id, checksum),
                        )
                applied.append(migration_id)
    except (OSError, psycopg.Error, RuntimeError) as error:
        if isinstance(error, RuntimeError) and str(error).startswith("migration checksum changed:"):
            raise
        raise RuntimeError("database migration failed; the active migration was rolled back") from None
    return applied


def write_run_report(
    report_dir: Path,
    run_id: str,
    mode: str,
    source_root: Path,
    inventory: list[SourceFile],
) -> Path:
    counts: dict[str, int] = {}
    for item in inventory:
        counts[item.outcome] = counts.get(item.outcome, 0) + 1

    report = {
        "report_version": 1,
        "run_id": run_id,
        "mode": mode,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "source_root": str(source_root),
        "summary": {
            "file_count": len(inventory),
            "byte_count": sum(item.byte_size for item in inventory),
            "row_count": sum(item.row_count for item in inventory),
            "issue_count": sum(item.issue_count for item in inventory),
            "outcomes": dict(sorted(counts.items())),
        },
        "files": [
            {
                "relative_path": item.relative_path,
                "content_hash": item.content_hash,
                "byte_size": item.byte_size,
                "extension": item.extension,
                "detected_type": item.detected_type,
                "table_family": item.table_family,
                "filesystem_modified_at": item.filesystem_modified_at,
                "outcome": item.outcome,
                "issue": item.issue,
                "row_count": item.row_count,
                "issue_count": item.issue_count,
                "field_schema": item.field_schema,
            }
            for item in inventory
        ],
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{run_id}.json"
    temporary_path = report_path.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(report, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(report_path)
    return report_path


def _chronology_value(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def resolve_source_versions(
    versions: Sequence[dict[str, object]],
) -> dict[str, list[dict[str, object]]]:
    groups: dict[str, list[dict[str, object]]] = {}
    issues: list[dict[str, object]] = []
    selected: list[dict[str, object]] = []

    for version in versions:
        legacy_key = version.get("legacy_key")
        row_id = str(version.get("source_row_version_id", "unknown"))
        if not isinstance(legacy_key, str) or not legacy_key.strip():
            issues.append(
                {
                    "category": "identity_ambiguity",
                    "source_row_version_ids": [row_id],
                    "detail": "source version has no verified business identity",
                }
            )
            continue
        groups.setdefault(legacy_key, []).append(version)

    for legacy_key in sorted(groups):
        group = groups[legacy_key]
        fingerprints = {
            json.dumps(item.get("payload"), sort_keys=True, separators=(",", ":"))
            for item in group
        }
        if len(group) == 1 or len(fingerprints) == 1:
            selected.append(
                {
                    **group[0],
                    "selection_reason": None,
                    "supporting_source_row_version_ids": [
                        str(item.get("source_row_version_id", "unknown"))
                        for item in sorted(
                            group,
                            key=lambda item: str(
                                item.get("source_row_version_id", "unknown")
                            ),
                        )
                    ],
                }
            )
            continue

        chronology_fields = (
            (
                "record_date_trusted",
                "record_updated_at",
                "newest_trusted_record_date",
            ),
            (
                "backup_date_trusted",
                "backup_chronology",
                "newest_trusted_backup_date",
            ),
        )
        winner: dict[str, object] | None = None
        selection_reason: str | None = None
        for trusted_field, value_field, reason in chronology_fields:
            if not all(item.get(trusted_field) is True for item in group):
                continue
            chronology = [
                _chronology_value(item.get(value_field)) for item in group
            ]
            if any(value is None for value in chronology):
                continue
            try:
                newest = max(value for value in chronology if value is not None)
            except TypeError:
                continue
            winners = [
                item
                for item, value in zip(group, chronology, strict=True)
                if value == newest
            ]
            if len(winners) == 1:
                winner = winners[0]
                selection_reason = reason
            break

        if winner is None:
            issues.append(
                {
                    "category": "chronology_conflict",
                    "source_row_version_ids": sorted(
                        str(item.get("source_row_version_id", "unknown"))
                        for item in group
                    ),
                    "detail": "conflicting versions lack a unique, comparable trusted chronology",
                }
            )
            continue

        selected.append(
            {
                **winner,
                "selection_reason": selection_reason,
                "supporting_source_row_version_ids": sorted(
                    str(item.get("source_row_version_id", "unknown"))
                    for item in group
                ),
            }
        )

    return {"selected": selected, "issues": issues}


def build_parser() -> argparse.ArgumentParser:
    script_dir = Path(__file__).resolve().parent
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    parser = argparse.ArgumentParser(
        description="Inventory and safely import phase-one Bassit billing data."
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=script_dir / "source_data",
        help="source collection to inventory (default: ./source_data)",
    )
    parser.add_argument("--server", default="srd_server", help="PostgreSQL server")
    parser.add_argument("--database", default="srd_data", help="PostgreSQL database")
    parser.add_argument("--schema", default="dbo", help="PostgreSQL schema")
    parser.add_argument(
        "--credentials-file",
        type=Path,
        default=Path(r"C:\src\creds\credentials_postgress.txt"),
        help="external file containing PostgreSQL connection settings",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=local_app_data / "BassitImporter" / "reports",
        help="directory for safe run and review reports",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="allow PostgreSQL writes (default is validation only)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        source_root = args.source_dir.resolve(strict=True)
        if not source_root.is_dir():
            raise ValueError("source directory is not a directory")
        report_dir = args.report_dir.resolve()
        if report_dir == source_root or source_root in report_dir.parents:
            raise ValueError("report directory must be outside the source directory")

        credentials = load_credentials(args.credentials_file)
        target = preflight_database(
            credentials, args.server, args.database, args.schema
        )
        inventory = inventory_source_files(source_root)
        run_id = str(uuid4())
        mode = "apply" if args.apply else "dry_run"
        stage_summary = {"row_count": 0, "issue_count": 0, "error_count": 0}
        if args.apply:
            apply_migrations(
                credentials, Path(__file__).resolve().parent / "migrations", True
            )
            stage_summary = stage_source_collection(
                credentials, source_root, inventory, run_id
            )
        else:
            stage_summary = analyze_source_collection(inventory)
        report_path = write_run_report(
            report_dir, run_id, mode, source_root, inventory
        )

        outcomes: dict[str, int] = {}
        for item in inventory:
            outcomes[item.outcome] = outcomes.get(item.outcome, 0) + 1
        print(f"Run: {run_id} ({mode})")
        print(f"Target: {target['database']} / {target['schema']} (PostgreSQL {target['server_version']})")
        print(f"Files inventoried: {len(inventory)}")
        row_label = "Rows staged" if args.apply else "Rows decoded"
        print(f"{row_label}: {stage_summary['row_count']}")
        print(f"Review issues: {stage_summary['issue_count']}")
        print("File outcomes: " + json.dumps(dict(sorted(outcomes.items()))))
        print(f"Report: {report_path}")

        has_review = any(
            item.outcome in {"review", "partial", "failed", "unsupported"}
            or item.issue_count
            for item in inventory
        )
        return 2 if has_review else 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Import preflight failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())