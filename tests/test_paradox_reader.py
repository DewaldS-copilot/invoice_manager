from __future__ import annotations

import tempfile
import unittest
from datetime import time
from pathlib import Path

from pypxlib import PXError

from import_bassit import normalize_paradox_value, open_paradox_table


class ParadoxReaderTests(unittest.TestCase):
    def test_time_and_non_finite_values_are_explicit(self) -> None:
        self.assertEqual(normalize_paradox_value(time(1, 2, 3)), "01:02:03")
        self.assertEqual(
            normalize_paradox_value(float("inf")),
            {"$non_finite_numeric": "inf"},
        )

    def test_zero_byte_table_is_reported_as_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "empty.DB"
            path.write_bytes(b"")
            with open_paradox_table(path) as (fields, rows):
                self.assertEqual(fields, [])
                self.assertEqual(list(rows), [])

    def test_unreadable_table_is_not_reported_as_decoded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "invalid.DB"
            path.write_bytes(b"not a Paradox table")
            with self.assertRaises(PXError):
                with open_paradox_table(path):
                    self.fail("invalid table unexpectedly opened")

    def test_local_smsa_table_opens_when_available(self) -> None:
        path = Path(__file__).resolve().parents[1] / "source_data" / "srd" / "Smsa.DB"
        if not path.is_file():
            self.skipTest("local Bassit source collection is not available")
        with open_paradox_table(path) as (fields, rows):
            self.assertEqual(len(fields), 165)
            first_row = next(rows)
            self.assertEqual(first_row["row_locator"], "record:1")
            self.assertEqual(set(first_row["payload"]), set(fields))


if __name__ == "__main__":
    unittest.main()