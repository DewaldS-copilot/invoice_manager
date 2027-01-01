# Implementation Plan: Phase 1 Bassit Data Import

**Branch**: `feature-data-stuff` | **Date**: 2027-01-01 | **Spec**: [spec.md](./spec.md)

## Summary

Deliver a runnable Python command-line importer for phase 1 only. It will inventory each Bassit export snapshot, decode supported DBF and Paradox table data, retain snapshot/file/row provenance, stage source versions, resolve canonical billing records deterministically, validate relationships, and load accepted records into PostgreSQL server `srd_server`, database `srd_data`, under schema `dbo`. Re-running an unchanged collection must not duplicate or rewrite canonical business records. Unsupported files and ambiguous records receive explicit outcomes for review rather than being silently ignored or promoted.

## Scope and Design Decisions

- Treat each export directory as a snapshot; the 2027-01-01 inventory found ten snapshots, 30,398 files and approximately 4.59 GB. The previously staged database contains only the original 3,562-file `source_data/srd` snapshot.
- Inspect and classify every file in every snapshot; treat Paradox indexes/sidecars as part of their table family, not as independent row tables. Preserve the snapshot directory in `SourceFile.relative_path`.
- Same-snapshot comparisons support an invoice-detail/header relationship between `Smsa(CODE, REF)` and `Smdt(CODE, REF)`. Validate document type, header and detail grain, line key uniqueness, cross-snapshot exceptions, and snapshot chronology before accepting these mappings.
- `Smdt.DB` is zero bytes in the current `srd` export but contains 49,565 to 84,321 rows in tested dated snapshots. `Workmf` is a candidate secondary debtor/matter association, not the presumptive invoice header.
- The supplied `source_data/screenshots/invoice sample.PNG` is labeled `STATEMENT`; resolve whether PDF scope is invoices, statements, or both before treating it as a template contract.
- Preserve GLACC/OGLACC as source-table mappings only after their 67-column schemas and duplicate 1,620-row relationship behavior are analyzed.
- Import the billing/invoice tables and required related client/reference tables. Inventory unrelated tables, PDFs, and other documents, but do not parse them into production billing tables unless source analysis proves they are required.
- Preserve original table-shaped source data and source-file/row provenance separately from normalized canonical billing records.
- Select newer values only from trustworthy record or backup chronology. Tied, missing, or contradictory chronology and uncertain identities go to a review queue.
- Default to validation/dry-run. Require an explicit `--apply` for database writes.
- Keep the source directory and credentials outside version control; never log passwords or source row values in ordinary reports.

## Technical Context

**Language/Version**: Python 3.15.2 is available in the local Windows environment; pin the supported minimum during implementation after dependency compatibility checks.

**Primary Dependencies**: `pypxlib` for Paradox reading; Psycopg 3 for PostgreSQL access; the existing DBF reader in `probe_source_data.py` for validated DBF parsing. The PDF sample workflow will declare and compatibility-test `pypdf` before use; version 7.4.2 was used for exploratory extraction from a temporary directory. Add record locators, provenance, conflict state, and transaction-safe loading before production use.

**Storage**: PostgreSQL server `srd_server`, database `srd_data`, schema `dbo`. Keep source/import state and canonical billing data in `dbo` unless separate schemas are granted later. Exact server version is checked by importer preflight.

**Testing**: Python `unittest` for parser and resolver units; PostgreSQL integration tests in a disposable database for constraints, transactions, repeat runs, and conflict behavior. The repository has an existing dependency manifest and unittest suite. Do not use the live `srd_data` database as the disposable test environment.

**Target Platform**: Windows local operator workstation with access to `C:\src\invoice_manager\source_data` and PostgreSQL server `srd_server`.

**Project Type**: Standalone operator-run Python CLI; the phase-2 web application is outside this plan.

**Performance Goals**: Stream or batch table rows rather than materializing the full collection; report per-file progress and totals. Establish a full-import baseline during dry-run because total row counts and target runtime are not yet known.

**Constraints**: The ten snapshots contain approximately 30,398 entries spanning Paradox tables and sidecars, DBF, PDFs, text, and other files. Read `server`, `database`, `username`, `password`, and `port` from `C:\src\creds\credentials_postgress.txt`. The verified target is server `srd_server`, database `srd_data`, and schema `dbo`. The `contributer` account can create databases and create objects in `dbo`, but cannot create objects in `public` without a grant. Never log or commit credential values or rely on superuser access.

**Scale/Scope**: Ten export snapshots contain 30,398 files. The importer has staged only the original `srd` snapshot. Candidate billing tables include `Smsa`, `Smdt`, `Crct`, `Crca`, `Crcontracts`, `Workmf`, `Worktf`, `Crcadet`, `Crcatrans`, `Crcarecon`, and CBBond family tables. Repeated backup files and older source versions are expected.

## PDF-Matched Test-Table Sample

**Goal**: Select a small, operator-specified set of actual invoice PDFs, find their corresponding staged database records, and load verified invoice samples into the existing `srd_data.dbo.test_table`. This is a test dataset, not canonical customer or invoice promotion; it must not change `dbo.canonical_client`, `dbo.invoice`, `dbo.invoice_line`, or existing staged evidence.

**Observed target**: On 2027-01-01, `dbo.test_table` existed with one nullable `bigint` column, `col1`, and zero rows. The connected `contributer` role has INSERT and UPDATE but is not the table owner. This column alone cannot store an invoice, its details, or provenance. Recheck schema, existing rows, permissions, and ownership immediately before any write; do not assume the observed empty state persists.

**Gate: target compatibility**: The proposed sample schema in `data-model.md` requires an owner-approved additive extension to the existing table and a uniqueness constraint/index. Do not drop, truncate, rename, or replace `test_table`, alter `col1`, or change existing rows. PostgreSQL table ownership or a suitably authorized owner must perform the DDL; CREATE privilege on `dbo` or INSERT/UPDATE grants do not authorize ALTER TABLE. Until owner approval and privileges are established, the sample implementation may perform read-only matching and report a blocked apply, but must not claim to have loaded invoices. Any alternate destination or replacement table requires explicit user approval.

**Sample and matching**: Require a bounded, explicit PDF selection, starting with the already examined invoice and additional operator-selected samples; do not bulk-import all snapshots. Extract embedded text using a declared, compatibility-verified `pypdf` dependency. Classify invoice, statement, no-text, encrypted, and unreadable documents; do not turn statements or unlabeled token matches into invoices. Preserve exact PDF path, bytes hash, page, and document classification. Match labeled invoice/account fields to staged `Smsa` source rows using exact structured identifiers and corroborate customer, date, totals, and item-level detail where available; substring co-occurrence is a candidate only. Associate `Workmf` and recovered `Smdt` only when source provenance and same-snapshot or trusted chronology support the association. The current `srd/Smdt.DB` is empty, and dated headers are not staged: unmatched headers, uncertain customer keys, duplicate candidates, conflicting amounts, and untrusted chronology remain review-only. Do not use filenames alone to infer invoice identity.

**Grain and loading**: Proposed `test_table` sample grain is one verified invoice business identity, with all matched source invoice lines represented in a structured payload and links back to each staged source-row version and PDF. Preserve exact money and dates; retain the original source values and never invent a customer, header, or missing line. An approved business identity must be distinct from PDF/file hash and physical row locators. A database uniqueness constraint over the approved sample identity, parameterized writes, and transactional insert-or-no-op behavior must prevent duplicates across repeated PDFs, reruns, and snapshots. Conflicting versions, changed evidence, and unknown identity go to review, not last-write-wins. Preserve preexisting `test_table` rows; verify privilege and schema compatibility rather than silently changing the destination.

**Validation**: Default to dry-run and redact secrets and full customer/financial values in reports. Show selected, matched, ambiguous, skipped, no-text, and error counts. Produce a review manifest tying each candidate to its PDF hash, staged source-row IDs, proposed identity, validation results, and explicit operator decision. Apply must require that manifest and recompute its evidence against the current PDF and staged rows; reject stale, missing, or unapproved candidates. Verify exact sample line counts, amounts, dates and provenance against PDFs and staged rows; test rollback, repeat-run idempotency, duplicate snapshots and conflicting identifiers in a disposable PostgreSQL database before a separately authorized `--apply` to `srd_data.dbo.test_table`. One sample PDF previously corroborated two staged `Smsa` detail rows and one `Workmf` row, but customer identity and a current `Smdt` header remain unverified. Sample data is not production-ready until mapping review and the existing Phase 0 gate are satisfied.

## Constitution Check

The repository constitution contains only unfilled template placeholders, so it defines no ratified project gates. Provisional design gates for this plan are:

- Preserve provenance and provide a review path for every extracted record not promoted.
- Never choose conflict winners from processing order; ambiguous identity or chronology blocks promotion.
- Enforce uniqueness and referential integrity in PostgreSQL, not only in application logic.
- Keep the default run non-mutating and require explicit authorization for writes.
- Keep credentials and source data out of version control and redact sensitive record values from reports.
- Create and modify import objects only in `srd_data.dbo` unless an administrator grants another schema.
- Verify behavior with parser unit tests and PostgreSQL integration tests, including idempotent reruns.

**Gate before research**: PASS. The probe baseline is factual and the unresolved work is bounded to source-table mapping and canonical identity verification before apply.

## Project Structure

### Documentation (this feature)

```text
specs/001-bassit-billing-redevelopment/
├── plan.md
├── research.md
├── snapshot-relationship-analysis-2027-01-01.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── importer-cli.md
```

### Source Code (repository root)

```text
import_bassit.py                 # operator entry point for inventory, validation, and apply
migrations/                      # transactional dbo DDL and idempotency constraints
tests/
├── test_dbf_reader.py
├── test_paradox_reader.py
├── test_identity_and_resolution.py
├── test_manifest_and_reporting.py
└── integration/
    └── test_postgres_import.py
source_data/                     # local input only; remains ignored and untracked
```

**Structure Decision**: Keep the first importer as a focused root-level Python script, matching `probe_source_data.py` and the user's need for a directly runnable command. Keep tests separate and use adapters/helpers within the script initially; split modules only if the verified table mappings make the file difficult to maintain.

## Phase 0 Gate

NOT PASSED for the expanded snapshot collection. Before canonical promotion, inventory all snapshots, establish table grain, validate candidate primary/foreign keys and snapshot chronology, quantify cross-snapshot duplicates and orphans, and classify decode failures. The importer must account for every file even when a decoder is unavailable; page alignment is not successful decoding.

## Phase 1 Design Gate

The CLI supports raw staging with provenance and review states. Canonical mappings remain unresolved. Do not expand the applied collection to additional snapshots until snapshot-aware deduplication and rerun semantics are validated; do not promote invoice data until the `Smsa`/`Smdt` grain and keys are approved.

## Next Work: Snapshot Grain and Relationship Validation

Complete tasks T020-T032 in `tasks.md` before canonical mapping approval. These tasks establish export scope, compare table schemas and grains, validate `Smsa` detail against `Smdt` headers, test invoice-line key candidates, identify the client source, classify `Workmf` as a supplemental relation, define snapshot chronology/deduplication, reconcile the statement example with PDF scope, and record damaged-table outcomes. Only then proceed to deterministic resolution, relationship constraints, and canonical promotion.

## Complexity Tracking

No constitution violations. The target keeps immutable source evidence, import state, and canonical billing data together in `srd_data.dbo`, consistent with the verified privileges granted to `contributer`. Separate schemas are not assumed until an administrator grants an additional schema.
