from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from import_bassit import SourceFile, inventory_source_files, write_run_report


class ManifestAndReportingTests(unittest.TestCase):
    def test_inventory_hashes_files_and_groups_companions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "Ledger.DB").write_bytes(b"table")
            (root / "Ledger.PX").write_bytes(b"index")
            (root / "notes.txt").write_text("archive", encoding="utf-8")

            items = inventory_source_files(root)

        by_path = {item.relative_path: item for item in items}
        self.assertEqual(len(items), 3)
        self.assertEqual(by_path["Ledger.PX"].outcome, "excluded_companion")
        self.assertEqual(by_path["Ledger.PX"].table_family, "Ledger")
        self.assertEqual(by_path["notes.txt"].outcome, "archived_document")
        self.assertTrue(all(item.content_hash for item in items))

    def test_report_contains_safe_file_outcomes_not_payloads(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            base = Path(temporary_directory)
            source_root = base / "source"
            source_root.mkdir()
            item = SourceFile(
                path=source_root / "invoice.pdf",
                relative_path="invoice.pdf",
                content_hash="a" * 64,
                byte_size=12,
                extension=".pdf",
                detected_type="pdf_document",
                table_family=None,
                filesystem_modified_at=None,
                outcome="archived_document",
            )
            report_path = write_run_report(
                base / "reports", "test-run", "dry_run", source_root, [item]
            )
            raw = report_path.read_text(encoding="utf-8")
            report = json.loads(raw)

        self.assertEqual(report["summary"]["file_count"], 1)
        self.assertEqual(report["files"][0]["relative_path"], "invoice.pdf")
        self.assertNotIn("password", raw.lower())
        self.assertNotIn('"payload"', raw)


if __name__ == "__main__":
    unittest.main()