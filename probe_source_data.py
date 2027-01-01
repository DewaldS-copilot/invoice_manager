"""Check source_data readability and create a PostgreSQL DBF proof-of-concept."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import struct
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

try:
    from pypxlib import Table as ParadoxTable
except ImportError:
    ParadoxTable = None

CHUNK_SIZE = 1024 * 1024
DBF_ENCODING = "cp1252"
SQL_BATCH_SIZE = 250
PARADOX_ENCODING = "cp1252"
INVOICE_COLUMNS = (
    "Ainumber",
    "CODE",
    "REF",
    "LINENO",
    "LINETYPE",
    "TYPE",
    "DATE",
    "TDATE",
    "STCODE",
    "DESC",
    "QTY",
    "SPRICE",
    "SALES",
    "VIE",
    "VAMT",
    "VTOTAL",
)
INVOICE_COLUMN_TYPES = {
    "Ainumber": "BIGINT",
    "CODE": "VARCHAR(12)",
    "REF": "VARCHAR(12)",
    "LINENO": "INTEGER",
    "LINETYPE": "CHAR(1)",
    "TYPE": "CHAR(2)",
    "DATE": "DATE",
    "TDATE": "DATE",
    "STCODE": "VARCHAR(15)",
    "DESC": "VARCHAR(50)",
    "QTY": "NUMERIC(20, 5)",
    "SPRICE": "NUMERIC(20, 5)",
    "SALES": "NUMERIC(15, 2)",
    "VIE": "CHAR(1)",
    "VAMT": "NUMERIC(15, 2)",
    "VTOTAL": "NUMERIC(15, 2)",
}
INVOICE_DECIMAL_PLACES = {
    "QTY": 5,
    "SPRICE": 5,
    "SALES": 2,
    "VAMT": 2,
    "VTOTAL": 2,
}
EMPTY_PARADOX_DATE = date(1899, 12, 30)


@dataclass
class DbfField:
    name: str
    kind: str
    length: int
    decimals: int


@dataclass
class DbfTable:
    path: Path
    fields: list[DbfField]
    records: list[list[str | None]]
    record_numbers: list[int]
    deleted_records: int


class ProbeError(Exception):
    """Raised when a file can be read but fails a structural check."""


def read_fully(path: Path) -> bytes:
    chunks: list[bytes] = []
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            chunks.append(chunk)
    return b"".join(chunks)


def parse_dbf(path: Path, data: bytes) -> DbfTable:
    if len(data) < 33:
        raise ProbeError("DBF header is too short")

    record_count, header_length, record_length = struct.unpack_from("<IHH", data, 4)
    if header_length < 33 or header_length > len(data):
        raise ProbeError(f"invalid DBF header length: {header_length}")
    if record_length < 1:
        raise ProbeError("invalid DBF record length")

    fields: list[DbfField] = []
    offset = 32
    while offset < header_length:
        if data[offset] == 0x0D:
            break
        descriptor = data[offset : offset + 32]
        if len(descriptor) != 32:
            raise ProbeError("truncated DBF field descriptor")
        try:
            name = descriptor[:11].split(b"\0", 1)[0].decode("ascii")
        except UnicodeDecodeError as error:
            raise ProbeError("DBF field name is not ASCII") from error
        kind = chr(descriptor[11])
        length, decimals = descriptor[16], descriptor[17]
        if not name or length == 0:
            raise ProbeError("DBF has an empty field name or zero-width field")
        fields.append(DbfField(name, kind, length, decimals))
        offset += 32
    else:
        raise ProbeError("DBF field descriptor terminator is missing")

    if not fields:
        raise ProbeError("DBF contains no fields")
    if 1 + sum(field.length for field in fields) != record_length:
        raise ProbeError("DBF record length does not match its field widths")
    expected_length = header_length + record_count * record_length
    if len(data) not in (expected_length, expected_length + 1):
        raise ProbeError(
            f"DBF size mismatch: expected {expected_length} bytes, got {len(data)}"
        )
    if len(data) == expected_length + 1 and data[-1] != 0x1A:
        raise ProbeError("unexpected byte after the final DBF record")

    records: list[list[str | None]] = []
    record_numbers: list[int] = []
    deleted_records = 0
    for record_index in range(record_count):
        start = header_length + record_index * record_length
        record = data[start : start + record_length]
        if len(record) != record_length:
            raise ProbeError(f"record {record_index + 1} is truncated")
        if record[0:1] == b"*":
            deleted_records += 1
            continue
        if record[0:1] != b" ":
            raise ProbeError(
                f"record {record_index + 1} has invalid deletion marker"
            )

        values: list[str | None] = []
        field_offset = 1
        for field in fields:
            raw = record[field_offset : field_offset + field.length]
            field_offset += field.length
            values.append(parse_dbf_value(field, raw, record_index + 1))
        records.append(values)
        record_numbers.append(record_index + 1)

    return DbfTable(path, fields, records, record_numbers, deleted_records)


def parse_dbf_value(field: DbfField, raw: bytes, record_number: int) -> str | None:
    value = raw.decode(DBF_ENCODING).strip()
    kind = field.kind.upper()
    if kind in {"C", "V"}:
        return value
    if kind in {"N", "F"}:
        if not value:
            return None
        try:
            number = Decimal(value)
        except InvalidOperation as error:
            raise ProbeError(
                f"invalid numeric value in record {record_number}, field {field.name}"
            ) from error
        if not number.is_finite():
            raise ProbeError(
                f"non-finite number in record {record_number}, field {field.name}"
            )
        return format(number, "f")
    if kind == "D":
        if not value:
            return None
        try:
            return dt.datetime.strptime(value, "%Y%m%d").date().isoformat()
        except ValueError as error:
            raise ProbeError(
                f"invalid date in record {record_number}, field {field.name}"
            ) from error
    if kind == "L":
        if value.upper() in {"T", "Y"}:
            return "TRUE"
        if value.upper() in {"F", "N"}:
            return "FALSE"
        if value in {"", "?"}:
            return None
        raise ProbeError(
            f"invalid logical value in record {record_number}, field {field.name}"
        )
    raise ProbeError(
        f"unsupported DBF type {field.kind!r} in field {field.name}"
    )


def quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def quote_literal(value: str | None) -> str:
    if value is None:
        return "NULL"
    if "\0" in value:
        raise ProbeError("PostgreSQL text values cannot contain NUL characters")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        escaped = (
            value.replace("\\", "\\\\")
            .replace("'", "''")
            .replace("\b", "\\b")
            .replace("\f", "\\f")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
            .replace("\v", "\\v")
        )
        return "E'" + escaped + "'"
    return "'" + value.replace("'", "''") + "'"


def postgres_type(field: DbfField) -> str:
    kind = field.kind.upper()
    if kind in {"C", "V"}:
        return f"VARCHAR({field.length})"
    if kind in {"N", "F"}:
        return f"NUMERIC({field.length}, {field.decimals})"
    if kind == "D":
        return "DATE"
    if kind == "L":
        return "BOOLEAN"
    raise ProbeError(f"unsupported SQL type for DBF field {field.name}")


def write_table_sql(table: DbfTable, output: list[str]) -> None:
    table_name = quote_identifier(table.path.stem)
    columns = [quote_identifier(field.name) for field in table.fields]
    output.append(f"CREATE TABLE IF NOT EXISTS {table_name} (")
    output.append(
        ",\n".join(
            f"    {quote_identifier(field.name)} {postgres_type(field)}"
            for field in table.fields
        )
    )
    output.append(");")
    output.append("")

    if not table.records:
        return
    column_list = ", ".join(columns)
    for batch_start in range(0, len(table.records), SQL_BATCH_SIZE):
        batch = table.records[batch_start : batch_start + SQL_BATCH_SIZE]
        output.append(f"INSERT INTO {table_name} ({column_list}) VALUES")
        row_literals = [
            "    (" + ", ".join(quote_literal(value) for value in row) + ")"
            for row in batch
        ]
        output.append(",\n".join(row_literals) + ";")
        output.append("")


def semantic_check(path: Path, data: bytes) -> tuple[str | None, str | None]:
    suffix = path.suffix.lower()
    if suffix == ".db":
        if not data:
            return "empty Borland/Paradox .DB placeholder", (
                "empty .DB file; table rows could not be verified"
            )
        if len(data) < 1024 or len(data) % 1024:
            raise ProbeError("Paradox .DB file is not a complete 1 KiB page multiple")
        return "Borland/Paradox candidate; page-aligned, not decoded", None
    if suffix == ".dbf":
        return "dBase DBF; structure and records validated", None
    if suffix == ".pdf":
        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
            raise ProbeError("invalid or incomplete PDF signature/trailer")
        return "PDF signature and trailer present", None
    if suffix in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8") or not data.rstrip().endswith(b"\xff\xd9"):
            raise ProbeError("invalid or incomplete JPEG signature")
        return "JPEG signature and trailer present", None
    if suffix in {".txt", ".bat"}:
        for encoding in ("utf-8-sig", DBF_ENCODING, "utf-16"):
            try:
                data.decode(encoding)
                return f"text decodes as {encoding}", None
            except UnicodeDecodeError:
                continue
        raise ProbeError("text file does not decode as UTF-8, CP1252, or UTF-16")
    return None, None


def make_sql(table: DbfTable) -> str:
    lines = [
        f"-- PostgreSQL proof-of-concept export for {table.path.name}.",
        "-- Paradox .DB tables are not decoded by this probe.",
        "BEGIN;",
        "",
    ]
    write_table_sql(table, lines)
    lines.extend(["COMMIT;", ""])
    return "\n".join(lines)


def make_invoice_sql(rows: list[dict[str, object]]) -> str:
    table_name = quote_identifier("Smsa")
    columns = ", ".join(quote_identifier(column) for column in INVOICE_COLUMNS)
    lines = [
        "-- Sample of invoice line records from source_data/srd/Smsa.DB.",
        "-- This is detail data only; the Smdt invoice-header file is empty.",
        "BEGIN;",
        "",
        f"CREATE TABLE IF NOT EXISTS {table_name} (",
        ",\n".join(
            f"    {quote_identifier(column)} {INVOICE_COLUMN_TYPES[column]}"
            for column in INVOICE_COLUMNS
        ),
        ");",
        "",
    ]
    if rows:
        lines.append(f"INSERT INTO {table_name} ({columns}) VALUES")
        values = []
        for row in rows:
            literals = [
                quote_invoice_value(column, row[column]) for column in INVOICE_COLUMNS
            ]
            values.append("    (" + ", ".join(literals) + ")")
        lines.append(",\n".join(values) + ";")
        lines.append("")
    lines.extend(["COMMIT;", ""])
    return "\n".join(lines)


def quote_invoice_value(column: str, value: object) -> str:
    if value is None or (
        column in {"DATE", "TDATE"} and value == EMPTY_PARADOX_DATE
    ):
        return "NULL"
    if isinstance(value, (date, datetime)):
        return quote_literal(value.isoformat())
    if isinstance(value, (int, float)):
        places = INVOICE_DECIMAL_PLACES.get(column)
        if places is None:
            return str(value)
        return format(Decimal(str(value)), f".{places}f")
    if isinstance(value, str):
        return quote_literal(value.strip())
    raise ProbeError(
        f"unsupported value type for invoice field {column}: {type(value).__name__}"
    )


def extract_invoice_sample(
    source_dir: Path, sample_count: int
) -> tuple[int, int, list[dict[str, object]]]:
    table_path = next(
        (
            path
            for path in source_dir.rglob("*")
            if path.is_file()
            and path.stem.casefold() == "smsa"
            and path.suffix.casefold() == ".db"
        ),
        None,
    )
    if table_path is None:
        return 0, 0, []
    if ParadoxTable is None:
        raise ProbeError(
            "invoice data requires pypxlib; install it with "
            "'python -m pip install pypxlib'"
        )

    with ParadoxTable(str(table_path), encoding=PARADOX_ENCODING) as table:
        missing_fields = [column for column in INVOICE_COLUMNS if column not in table.fields]
        if missing_fields:
            raise ProbeError(
                f"{table_path.name} is missing invoice fields: "
                + ", ".join(missing_fields)
            )

        invoice_counts: Counter[tuple[str, str]] = Counter()
        invoice_keys: list[tuple[str, str]] = []
        total_invoice_rows = 0
        for row in table:
            if str(row["TYPE"] or "").strip().upper() != "IN":
                continue
            reference = str(row["REF"] or "").strip()
            if not reference:
                continue
            key = (str(row["CODE"] or "").strip(), reference)
            if key not in invoice_counts:
                invoice_keys.append(key)
            invoice_counts[key] += 1
            total_invoice_rows += 1

        sample_keys = set(invoice_keys[:sample_count])
        sample_rows: list[dict[str, object]] = []
        for row in table:
            if str(row["TYPE"] or "").strip().upper() != "IN":
                continue
            key = (str(row["CODE"] or "").strip(), str(row["REF"] or "").strip())
            if key in sample_keys:
                sample_rows.append(
                    {column: row[column] for column in INVOICE_COLUMNS}
                )

    return total_invoice_rows, len(invoice_keys), sample_rows


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read and validate every file under source_data, then export supported "
            "DBF tables plus a small Paradox invoice-line sample to PostgreSQL SQL."
        )
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "source_data",
        help="directory to scan (default: ./source_data next to this script)",
    )
    parser.add_argument(
        "--sql-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "postgresql_probe",
        help="directory for table-named PostgreSQL SQL files",
    )
    parser.add_argument(
        "--invoice-sample-count",
        type=int,
        default=5,
        help="number of invoice references to include in the Smsa.sql sample",
    )
    args = parser.parse_args()

    if args.invoice_sample_count < 0:
        parser.error("--invoice-sample-count cannot be negative")

    source_dir = args.source_dir.resolve()
    if not source_dir.is_dir():
        parser.error(f"source directory does not exist: {source_dir}")

    files = sorted(path for path in source_dir.rglob("*") if path.is_file())
    readable = 0
    semantic_errors: list[str] = []
    warnings: list[str] = []
    classifications: Counter[str] = Counter()
    semantic_checks: Counter[str] = Counter()
    dbf_tables: list[DbfTable] = []
    dbf_errors: list[str] = []
    total_bytes = 0
    invoice_error: str | None = None
    invoice_total_rows = 0
    invoice_count = 0
    invoice_sample_rows: list[dict[str, object]] = []

    for path in files:
        try:
            data = read_fully(path)
            readable += 1
            total_bytes += len(data)
            classifications[path.suffix.lower() or "[no extension]"] += 1
        except OSError as error:
            semantic_errors.append(f"{path}: read failed: {error}")
            continue

        try:
            result, warning = semantic_check(path, data)
            if path.suffix.lower() == ".dbf":
                table = parse_dbf(path, data)
                dbf_tables.append(table)
            if result:
                semantic_checks[result] += 1
            if warning:
                warnings.append(f"{path}: {warning}")
        except (ProbeError, UnicodeError) as error:
            message = f"{path}: semantic check failed: {error}"
            semantic_errors.append(message)
            if path.suffix.lower() == ".dbf":
                dbf_errors.append(message)

    try:
        invoice_total_rows, invoice_count, invoice_sample_rows = (
            extract_invoice_sample(source_dir, args.invoice_sample_count)
        )
    except ProbeError as error:
        invoice_error = str(error)
        semantic_errors.append(f"Smsa invoice extraction failed: {invoice_error}")

    sql_files: list[Path] = []
    if dbf_tables:
        args.sql_dir.mkdir(parents=True, exist_ok=True)
        for table in dbf_tables:
            sql_path = args.sql_dir / f"{table.path.stem}.sql"
            sql_path.write_text(
                make_sql(table), encoding="utf-8", newline="\n"
            )
            sql_files.append(sql_path)
    if invoice_sample_rows:
        args.sql_dir.mkdir(parents=True, exist_ok=True)
        sql_path = args.sql_dir / "Smsa.sql"
        sql_path.write_text(
            make_invoice_sql(invoice_sample_rows), encoding="utf-8", newline="\n"
        )
        sql_files.append(sql_path)

    print("\n--- Summary ---")
    print(f"Files found: {len(files)}")
    print(f"Files fully readable: {readable}")
    print(f"Bytes read: {total_bytes:,}")
    print("File types: " + json.dumps(dict(sorted(classifications.items()))))
    print(
        "Semantic checks: "
        + json.dumps(dict(sorted(semantic_checks.items())))
    )
    print(f"Validated DBF tables: {len(dbf_tables)}")
    for table in dbf_tables:
        print(
            f"  {table.path.relative_to(source_dir)}: "
            f"{len(table.records)} active rows, "
            f"{table.deleted_records} deleted rows, {len(table.fields)} fields"
        )
    print(f"DBF semantic failures: {len(dbf_errors)}")
    print(
        "Paradox tables: Smsa invoice lines decoded; other .DB rows not extracted"
    )
    print("Paradox indexes/sidecars: readability checked only; row data not extracted")
    if invoice_error:
        print(f"Invoice extraction error: {invoice_error}")
    else:
        print(
            f"Invoice details: {invoice_total_rows} lines across "
            f"{invoice_count} invoice references in Smsa.DB"
        )
        print(
            f"Invoice SQL sample: {len(invoice_sample_rows)} lines from up to "
            f"{args.invoice_sample_count} invoices"
        )
    if sql_files:
        print(f"PostgreSQL proof-of-concept folder: {args.sql_dir.resolve()}")
        for sql_path in sql_files:
            print(f"  {sql_path.name}")
    if warnings:
        print(f"Warnings: {len(warnings)}")
        for warning in warnings:
            print(f"WARNING  {warning}")
    if semantic_errors:
        print(f"Read/semantic failures: {len(semantic_errors)}")
        for error in semantic_errors:
            print(f"ERROR  {error}")
    else:
        print("Read/semantic failures: 0")

    return 1 if readable != len(files) or semantic_errors else 0


if __name__ == "__main__":
    sys.exit(main())
