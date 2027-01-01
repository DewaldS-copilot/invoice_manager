from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from import_bassit import decode_dbf_rows
from probe_source_data import ProbeError, parse_dbf


def make_dbf(records: list[tuple[bytes, bytes]]) -> bytes:
    field = bytearray(32)
    field[:3] = b"AMT"
    field[11] = ord("N")
    field[16] = 5
    field[17] = 2
    header_length = 65
    record_length = 6
    header = bytearray(header_length)
    header[0] = 3
    struct.pack_into("<IHH", header, 4, len(records), header_length, record_length)
    header[32:64] = field
    header[64] = 0x0D
    return bytes(header) + b"".join(marker + value for marker, value in records)


class DbfReaderTests(unittest.TestCase):
    def test_malformed_header_is_rejected(self) -> None:
        with self.assertRaises(ProbeError):
            parse_dbf(Path("malformed.DBF"), b"short")

    def test_deleted_rows_keep_physical_record_locators(self) -> None:
        data = make_dbf(
            [
                (b" ", b" 1.25"),
                (b"*", b"99.99"),
                (b" ", b" 3.50"),
            ]
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "fixture.DBF"
            table = parse_dbf(path, data)
            self.assertEqual(table.deleted_records, 1)
            self.assertEqual(table.record_numbers, [1, 3])
            path.write_bytes(data)
            fields, rows = decode_dbf_rows(path)

        self.assertEqual(fields, ["AMT"])
        self.assertEqual([row["row_locator"] for row in rows], ["record:1", "record:3"])
        self.assertEqual([row["payload"]["AMT"] for row in rows], ["1.25", "3.50"])

    def test_local_glacc_and_oglacc_baseline_when_available(self) -> None:
        source_root = Path(__file__).resolve().parents[1] / "source_data" / "srd"
        for filename in ("GLACC.DBF", "OGLACC.DBF"):
            path = source_root / filename
            if not path.is_file():
                self.skipTest("local Bassit source collection is not available")
            fields, rows = decode_dbf_rows(path)
            self.assertEqual(len(fields), 67)
            self.assertEqual(len(rows), 1620)


if __name__ == "__main__":
    unittest.main()