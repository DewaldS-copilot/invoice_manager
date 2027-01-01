# Phase 1 Importer Quickstart and Validation

This guide describes the implemented raw-staging workflow for the original `srd` export. `source_data` now contains ten snapshots; the nine additional exports have not been staged. Canonical billing rows are not promoted until snapshot-aware grain, keys, and relationships are verified.

## Prerequisites

- The credential file at `C:\src\creds\credentials_postgress.txt` contains `server`, `database`, `username`, `password`, and `port`. The importer uses server `srd_server`, database `srd_data`, and schema `dbo`. Never paste or print credential values.

## Install and Inspect

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\import_bassit.py --help
```

The help command must not connect for writes or read source row payloads.

## Inventory and Dry Run

Run the complete inventory and validation without `--apply`:

```powershell
.\.venv\Scripts\python.exe .\import_bassit.py --source-dir "C:\src\invoice_manager\source_data" --server srd_server --database srd_data --schema dbo --credentials-file "C:\src\creds\credentials_postgress.txt"
```

Expected results:

- A deterministic summary accounts for every discovered file as a table input, unchanged file, companion, archived document, unsupported type, partial file, or failure.
- Every decoded table row appears in the report with its source path, logical table, row count, and field schema; row payloads are not included.
- Because source identities and relationships remain unverified, decoded rows are counted as review items rather than eligible canonical promotions.
- PDFs and other documents are classified but are not parsed into billing rows; companion files are associated with their table family.
- No database rows are inserted or changed in dry-run mode.

Review all unsupported files, partial groups, and identity/chronology/relationship issues. Confirm the verified table mappings and identities before using apply mode. An unresolved golden-record or relationship conflict must remain in the review set.

## Apply and Verify Idempotency

Only after reviewing the dry-run, apply accepted records:

```powershell
.\.venv\Scripts\python.exe .\import_bassit.py --source-dir "C:\src\invoice_manager\source_data" --server srd_server --database srd_data --schema dbo --credentials-file "C:\src\creds\credentials_postgress.txt" --apply
```

Expected results:

- The run records an outcome for all files and stages decoded rows in `dbo.source_row_version` with file hashes, physical row locators, payloads, and row fingerprints.
- Unresolved rows remain attached to review issues. Canonical client, invoice, and invoice-line tables remain empty until field mappings and relationships are approved.
- A repeated identical `--apply` run reuses reviewed source-file versions and creates no duplicate source-row keys; it records a compact per-file issue while mapping review remains open.
- Editing the bytes at an existing source path creates a new file version and re-runs deterministic conflict resolution.

## Automated Checks

Run unit tests without connecting to PostgreSQL:

```powershell
python -m unittest discover -s tests
```

The PostgreSQL integration test is opt-in and requires `BASSIT_TEST_DSN` to name a disposable database other than `srd_data`.

## Observed Import State

The 2027-01-01 importer run covered only the original `source_data/srd` export: 3,562 files and 727,156 staged table rows. The expanded source tree contains ten snapshots, 30,398 files, and approximately 4.59 GB; the nine additional exports have not been imported. The original `srd/Smsa.DB` contains 113,051 rows, including 111,046 invoice-detail rows. Its `Smdt.DB` is zero bytes; dated snapshots contain readable Smdt headers. No canonical rows have been promoted.

The successful apply run recorded 3,562 source-file versions and staged 727,156 source-row versions in `srd_data.dbo`. A repeat apply left the source-row count unchanged, with zero duplicate `(source_file_id, table_name, row_locator)` keys. PostgreSQL still contains zero canonical clients, invoices, and invoice lines. Review is required for unresolved mappings and decode issues. Do not point `--apply` at the expanded snapshot set until tasks T020-T032 define snapshot identity, grain, keys, and repeat-run behavior.

Cross-export relationship evidence and the screenshot analysis are documented in [snapshot-relationship-analysis-2027-01-01.md](./snapshot-relationship-analysis-2027-01-01.md). The tested snapshots support `Smsa(CODE, REF)` invoice detail linking to one `Smdt(CODE, REF)` header, but full snapshot/key validation remains pending. The screenshot is a statement, so invoice PDF and statement PDF scope must be distinguished.

## Planned PDF Sample Validation

This workflow is not implemented. The proposed options and test-only output are defined in [the CLI contract](./contracts/importer-cli.md) and [the data model](./data-model.md). Existing `dbo.test_table` currently has only nullable `col1 bigint`; `contributer` is not its owner. An authorized owner must explicitly approve and apply the necessary additive schema/uniqueness changes before a sample apply can succeed. Never drop or replace the table or change existing rows.

1. Select a small, explicit set of source PDFs. Run the future sample mode without `--apply`; verify each selected file is classified, source provenance and candidate matches are reported, a review manifest is produced, and no database state changes.
2. Review exact invoice/customer identity, relevant date and totals, complete line detail and source-row links, and record explicit decisions in the manifest. Statements, no-text PDFs, conflicting or ambiguous matches, and missing customer/header evidence stay in review. Do not rely on filename or substring matches alone.
3. Use a disposable PostgreSQL database to test required schema, privileges, rollback, conflicting snapshot versions, duplicate PDF copies, and two identical runs. Check no duplicate business sample, lost line, or changed preexisting row occurs.
4. After the owner-approved target migration and explicit apply authorization, run the future sample mode with `--sample-review` and `--apply` against `srd_data.dbo.test_table`. Confirm stale manifests are rejected. Check the selected sample count, source provenance and line totals, then repeat and confirm no duplicate samples or canonical billing changes. Reports must not contain secrets or full customer/financial values.