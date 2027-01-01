from __future__ import annotations

import unittest

from import_bassit import resolve_source_versions


def version(
    row_id: str,
    amount: str,
    record_date: str | None = None,
    backup_date: str | None = None,
    legacy_key: str | None = "invoice-1",
    record_date_trusted: bool = False,
    backup_date_trusted: bool = False,
) -> dict[str, object]:
    return {
        "source_row_version_id": row_id,
        "legacy_key": legacy_key,
        "payload": {"amount": amount},
        "record_updated_at": record_date,
        "record_date_trusted": record_date_trusted,
        "backup_chronology": backup_date,
        "backup_date_trusted": backup_date_trusted,
    }


class IdentityResolutionTests(unittest.TestCase):
    def test_newest_trusted_record_timestamp_wins(self) -> None:
        result = resolve_source_versions(
            [
                version("old", "10", "2025-01-01T00:00:00+00:00", record_date_trusted=True),
                version("new", "12", "2025-03-01T00:00:00+00:00", record_date_trusted=True),
            ]
        )
        self.assertEqual(result["selected"][0]["source_row_version_id"], "new")
        self.assertEqual(
            result["selected"][0]["selection_reason"], "newest_trusted_record_date"
        )
        self.assertEqual(result["issues"], [])

    def test_backup_chronology_is_used_when_record_dates_are_not_trusted(self) -> None:
        result = resolve_source_versions(
            [
                version("old", "10", backup_date="2024-01-01", backup_date_trusted=True),
                version("new", "12", backup_date="2025-01-01", backup_date_trusted=True),
            ]
        )
        self.assertEqual(result["selected"][0]["source_row_version_id"], "new")
        self.assertEqual(
            result["selected"][0]["selection_reason"], "newest_trusted_backup_date"
        )

    def test_tied_chronology_and_conflicting_values_require_review(self) -> None:
        result = resolve_source_versions(
            [
                version("first", "10", "2025-01-01", record_date_trusted=True),
                version("second", "12", "2025-01-01", record_date_trusted=True),
            ]
        )
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["issues"][0]["category"], "chronology_conflict")

    def test_missing_chronology_and_identity_require_review(self) -> None:
        no_chronology = resolve_source_versions(
            [version("first", "10"), version("second", "12")]
        )
        self.assertEqual(no_chronology["selected"], [])
        self.assertEqual(no_chronology["issues"][0]["category"], "chronology_conflict")

        no_identity = resolve_source_versions([version("unknown", "10", legacy_key=None)])
        self.assertEqual(no_identity["selected"], [])
        self.assertEqual(no_identity["issues"][0]["category"], "identity_ambiguity")


if __name__ == "__main__":
    unittest.main()