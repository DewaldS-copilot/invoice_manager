from __future__ import annotations

import unittest
from uuid import uuid4

from import_bassit import (
    _insert_row_batch,
    _persist_rows,
    persistent_source_outcome,
)


class RecordingCursor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[tuple[object, ...]]]] = []

    def executemany(self, query: str, parameters: list[tuple[object, ...]]) -> None:
        self.calls.append((query, parameters))


class StagingTests(unittest.TestCase):
    def test_unchanged_run_preserves_review_state(self) -> None:
        self.assertEqual(
            persistent_source_outcome("unchanged", "review"), "review"
        )
        self.assertEqual(
            persistent_source_outcome("unchanged", "archived_document"),
            "archived_document",
        )

    def test_streamed_row_count_survives_batch_flush(self) -> None:
        cursor = RecordingCursor()
        row_count = [0]
        rows = (
            {"row_locator": f"record:{index}", "payload": {"value": index}}
            for index in range(501)
        )

        _persist_rows(cursor, uuid4(), uuid4(), "srd/Fixture", rows, row_count)

        self.assertEqual(row_count[0], 501)
        self.assertEqual(len(cursor.calls[0][1]), 500)
        self.assertEqual(len(cursor.calls[2][1]), 1)

    def test_row_batch_preserves_payload_and_creates_review_issue(self) -> None:
        cursor = RecordingCursor()
        source_file_id = uuid4()
        run_id = uuid4()
        rows = [
            {
                "table_name": "srd/Smsa",
                "row_locator": "record:7",
                "payload": {"AMOUNT": "1.2500", "DATE": None},
            }
        ]

        inserted = _insert_row_batch(
            cursor, source_file_id, run_id, "srd/Smsa", rows
        )
        repeated_cursor = RecordingCursor()
        _insert_row_batch(
            repeated_cursor, source_file_id, run_id, "srd/Smsa", rows
        )

        self.assertEqual(inserted, 1)
        row_insert = cursor.calls[0][1][0]
        issue_insert = cursor.calls[1][1][0]
        repeated_row_insert = repeated_cursor.calls[0][1][0]
        self.assertEqual(row_insert[0], repeated_row_insert[0])
        self.assertEqual(row_insert[2:4], ("srd/Smsa", "record:7"))
        self.assertEqual(row_insert[4].obj, rows[0]["payload"])
        self.assertEqual(issue_insert[1:5], (run_id, source_file_id, row_insert[0], "identity_ambiguity"))


if __name__ == "__main__":
    unittest.main()