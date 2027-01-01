# Tasks: Bassit Phase 1 Data Import

**Input**: Design documents under `specs/001-bassit-billing-redevelopment/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/importer-cli.md](./contracts/importer-cli.md), [quickstart.md](./quickstart.md)

**Organization**: This backlog covers phase-one data reconciliation only. User Stories 2 and 3 in `spec.md` are phase-two web application work and are outside the current implementation plan.

## Verified Data Readiness

The earlier 2027-01-01 importer run covered only the original `source_data/srd` export: 3,562 files (528,533,114 bytes) and 727,156 staged rows. PostgreSQL 18.6 on `srd_server/srd_data`, schema `dbo`, contains those 3,562 source-file versions, 727,156 unique source-row versions, and 531 unresolved table mappings. Canonical client, invoice, and invoice-line tables remain empty. The expanded source tree now contains ten snapshots, 30,398 files, and approximately 4.59 GB; the nine additional exports are not staged. Dated snapshots contain readable `Smdt` headers. See [snapshot-relationship-analysis-2027-01-01.md](./snapshot-relationship-analysis-2027-01-01.md) for cross-export evidence and current analysis gates.

## Format: `- [ ] [TaskID] [P?] [Story?] Description with file path`

## Phase 1: Setup

**Purpose**: Establish the runnable Python CLI and dependencies for the phase-one importer.

- [X] T001 Declare the validated CPython runtime and pin `pypxlib` plus Psycopg 3 dependencies in `requirements.txt`.
- [X] T002 Create the operator CLI entry point in `import_bassit.py` with the options in `specs/001-bassit-billing-redevelopment/contracts/importer-cli.md`.

## Phase 2: Foundational

**Purpose**: Build the safe inventory, file readers, PostgreSQL preflight, and schema foundations required before reconciliation.

- [X] T003 Implement recursive inventory in `import_bassit.py` using `SourceFile.source_file_id`, `SourceFile.relative_path`, `SourceFile.content_hash`, `SourceFile.byte_size`, `SourceFile.extension`, `SourceFile.detected_type`, `SourceFile.table_family`, and `SourceFile.filesystem_modified_at` from `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T004 Classify document, unsupported, failed, and companion outcomes in `import_bassit.py` using `SourceFile.outcome` and `SourceFile.table_family` from `specs/001-bassit-billing-redevelopment/data-model.md`; group Paradox sidecars with their table instead of treating them as row files.
- [X] T005 Reuse and adapt the validated DBF parsing behavior from `probe_source_data.py` in `import_bassit.py` so DBF field types, deleted-row handling, and row locators are retained.
- [X] T006 Implement Paradox table decoding in `import_bassit.py` with `pypxlib`; distinguish decoded, empty, and unreadable tables, and do not treat page alignment as successful decoding.
- [X] T007 Add credential-file parsing, secret redaction, and target preflight in `import_bassit.py`; require the configured `srd_server`/`srd_data`/`dbo` target and default to non-mutating behavior.
- [X] T008 Create source-state DDL in `migrations/001_phase1_source_state.sql` using the definitions in `specs/001-bassit-billing-redevelopment/data-model.md` for `ImportRun.run_id`, `ImportRun.started_at`, `ImportRun.finished_at`, `ImportRun.mode`, `ImportRun.source_root`, `ImportRun.status`, `ImportRun.file_count`, `ImportRun.row_count`, `ImportRun.promoted_count`, `ImportRun.review_count`, `ImportRun.error_count`, `SourceFile.source_file_id`, `SourceFile.relative_path`, `SourceFile.content_hash`, `SourceFile.outcome`, `SourceRowVersion.source_row_version_id`, `SourceRowVersion.source_file_id`, `SourceRowVersion.table_name`, `SourceRowVersion.row_locator`, `SourceTableMapping.source_table`, `SourceTableMapping.scope`, `ImportIssue.issue_id`, `ImportIssue.category`, and `ImportIssue.status`.
- [X] T009 Create canonical billing DDL in `migrations/002_phase1_billing.sql` after T008, using the definitions in `specs/001-bassit-billing-redevelopment/data-model.md` for `CanonicalClient.canonical_id`, `CanonicalClient.legacy_aliases`, `BillingReference.canonical_id`, `BillingReference.legacy_aliases`, `Invoice.invoice_id`, `Invoice.legacy_aliases`, `Invoice.client_id`, `InvoiceLine.invoice_line_id`, `InvoiceLine.invoice_id`, `CanonicalSourceLink.canonical_entity_type`, `CanonicalSourceLink.canonical_id`, `CanonicalSourceLink.source_row_version_id`, and `CanonicalSourceLink.selection_reason`.
- [X] T010 Add migration execution in `import_bassit.py` so DDL runs only with explicit `--apply`, targets `srd_data.dbo`, and rolls back failed transactions.
- [X] T011 Add safe human-readable and machine-readable report output in `import_bassit.py` using `ImportIssue.run_id`, `ImportIssue.source_file_id`, `ImportIssue.source_row_version_id`, and `ImportIssue.safe_detail` from `specs/001-bassit-billing-redevelopment/data-model.md`, including a file outcome for every discovered path without secrets or full customer/financial payloads.

## Phase 3: User Story 1 - Reconcile Legacy Billing Data (Priority: P1)

**Goal**: Stage and reconcile supported source records into a deduplicated, referentially valid billing dataset with provenance and a review path for unresolved data.

**Independent Test**: Run a dry-run on a representative source set and verify every file has an outcome, every decoded row is promoted or reviewable, relationships are valid for promoted records, and repeating an unchanged apply run creates no duplicate business records or value changes. Use a disposable PostgreSQL database for integration tests.

### Tests for User Story 1

- [X] T012 [P] [US1] Test DBF conversions, deleted rows, malformed input, and the GLACC/OGLACC 67-field samples in `tests/test_dbf_reader.py`.
- [X] T013 [P] [US1] Test Paradox decoding, sidecar grouping, empty tables, and unreadable table outcomes in `tests/test_paradox_reader.py`.
- [X] T014 [P] [US1] Test identity resolution, trustworthy chronology, tied or missing chronology, and deterministic conflict review in `tests/test_identity_and_resolution.py`.
- [X] T015 [P] [US1] Test complete file accounting, report outcomes, and redaction in `tests/test_manifest_and_reporting.py`.
- [ ] T016 [P] [US1] Test transactional constraints, source provenance, and identical-run idempotency against a disposable PostgreSQL database in `tests/integration/test_postgres_import.py`.

### Implementation for User Story 1

- [X] T017 [US1] Analyze and record source-table field schemas in `import_bassit.py` using `SourceTableMapping.source_table`, `SourceTableMapping.scope`, `SourceTableMapping.canonical_entity`, `SourceTableMapping.business_key_fields`, `SourceTableMapping.relationship_fields`, and `SourceTableMapping.chronology_fields` from `specs/001-bassit-billing-redevelopment/data-model.md`; keep mappings unresolved until reviewed.
- [X] T018 [US1] Stage decoded rows in `import_bassit.py` using the definitions in `specs/001-bassit-billing-redevelopment/data-model.md` for `SourceRowVersion.source_row_version_id`, `SourceRowVersion.source_file_id`, `SourceRowVersion.table_name`, `SourceRowVersion.row_locator`, `SourceRowVersion.legacy_key`, `SourceRowVersion.payload`, `SourceRowVersion.record_updated_at`, `SourceRowVersion.backup_chronology`, and `SourceRowVersion.row_fingerprint`.
- [X] T019 [P] [US1] Record anonymized evidence for one 76-line invoice and the aggregate `Smsa.CODE`/`Smsa.REF` comparisons with `Workmf.Debtorcode`/`Workmf.Invoicenumber` in `specs/001-bassit-billing-redevelopment/research.md`, without including identifiers or financial values.
- [X] T020 [US1] Inventory all ten export snapshots, file totals, paths, and candidate table families in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [X] T021 [US1] Compare `Smsa`, `Smdt`, `Workmf`, `Crct`, and `Crca` schema fingerprints, row counts, and basic decode outcomes across snapshots in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T022 [US1] Validate the invoice-header/detail join across every relevant snapshot using candidate `Smsa.CODE`/`Smsa.REF` and `Smdt.CODE`/`Smdt.REF`; test document types, one-header cardinality, unmatched groups, `Smdt.DATE`, and amount-total invariants in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T023 [US1] Establish `Smsa` invoice-line grain and candidate primary key by measuring nulls, duplicate collisions, and stability of `Ainumber` and `LINENO` within and across snapshots in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T024 [US1] Validate `Workmf` as a supplemental debtor/matter relationship, not a presumed invoice header, by reconciling composite-key coverage, duplicate grain, and amount/date exceptions against same-snapshot `Smdt` in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T025 [US1] Define snapshot chronology and cross-snapshot deduplication rules in `specs/001-bassit-billing-redevelopment/data-model.md`, preserving every `SourceRowVersion` while selecting canonical business rows only by approved keys and trusted chronology.
- [X] T026 [US1] Inspect `source_data/screenshots/invoice sample.PNG` and document its statement fields plus the unresolved invoice-PDF versus statement-PDF scope in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [X] T027 [US1] Compare decoder outcomes for `PRBATCH`, `Sfsystem`, `Thumbs`, `Crct`, `Crca`, and `Sttfexport` across snapshots, recording recoverable versus persistent failures in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T028 [US1] Reconcile invoice groups without an exact same-snapshot `Smdt` header and classify extra headers without `Smsa` details as non-invoice, out-of-scope, orphan, or review in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T029 [US1] Identify the client/customer source and validate debtor/client foreign-key candidates independently of `Workmf` matter rows in `specs/001-bassit-billing-redevelopment/data-model.md`.
- [ ] T030 [US1] Resolve duplicate source versions in `import_bassit.py` using approved snapshot chronology; preserve ambiguous dates and identities as `ImportIssue` records instead of selecting by processing order.
- [ ] T031 [US1] Validate required parent relationships in `import_bassit.py` after key approval, enforcing `Invoice.client_id` and `InvoiceLine.invoice_id` from `specs/001-bassit-billing-redevelopment/data-model.md` and reporting orphans.
- [ ] T032 [US1] Promote only records whose snapshot, grain, primary key, and foreign-key mappings are approved; preserve `CanonicalSourceLink.source_row_version_id` and `selection_reason` from `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T033 [US1] Implement complete dry-run and explicit `--apply` execution in `import_bassit.py`, including repeat-run handling and contract exit codes from `specs/001-bassit-billing-redevelopment/contracts/importer-cli.md`.

### Snapshot Validation

**Purpose**: Document the verified source limits and confirm the full read-only workflow before any production promotion.

- [ ] T034 [US1] Update `specs/001-bassit-billing-redevelopment/quickstart.md` with all ten snapshots, the original-srd-only staging boundary, invoice/statement output scope, and the approved relationship evidence.
- [ ] T035 [US1] Run the complete read-only inventory and dry-run across all ten snapshots; record per-snapshot file outcomes, row counts, mapping exceptions, and duplicate-grain findings in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md` without canonical writes.

### PDF-Backed Invoice Sample (US1, P1)

**Goal**: Extract and match a couple of operator-selected invoice PDFs to already staged source records, then load only verified sample data into new `srd_data.dbo` sample tables owned by `contributer`, without changing canonical tables or existing `dbo.test_table`.

**Independent Test**: Against a disposable PostgreSQL database, select two representative invoice PDFs and fixtures with known source rows; verify every PDF receives an outcome, compare approved sample headers and all line details to their sources, reject ambiguous/missing/stale matches, and apply the same reviewed input twice with unchanged sample counts and intact provenance. Apply a reviewed, verified sample to the live `srd_data.dbo` sample tables only after this check and target preflight pass.

**Design update required**: The latest request explicitly authorizes creating new sample tables in `srd_data.dbo`. This supersedes the older `dbo.test_table`-only destination in `plan.md`, `data-model.md`, `research.md`, `contracts/importer-cli.md`, and `quickstart.md`. T036 must align those artifacts first. Do not alter, drop, truncate, rename, or repurpose the existing `dbo.test_table`; do not write canonical client/invoice tables.

### Sample Implementation

- [ ] T036 [US1] Update `specs/001-bassit-billing-redevelopment/plan.md`, `specs/001-bassit-billing-redevelopment/data-model.md`, `specs/001-bassit-billing-redevelopment/research.md`, `specs/001-bassit-billing-redevelopment/contracts/importer-cli.md`, and `specs/001-bassit-billing-redevelopment/quickstart.md` to replace the prior `dbo.test_table` destination with new `dbo.sample_invoice`, `dbo.sample_invoice_line`, and provenance tables; retain the review, no-canonical-write, and idempotency gates.
- [ ] T037 [US1] Declare a Windows/Python-compatible `pypdf` dependency in `requirements.txt` and validate installation in the project virtual environment without copying customer PDFs into the repository.
- [ ] T038 [P] [US1] Add PDF text-extraction and document-classification checks for invoice, statement, multi-page, unreadable, encrypted, and no-text cases using synthetic fixtures in `tests/test_pdf_sample.py`.
- [ ] T039 [P] [US1] Add exact-identifier matching checks for misleading substrings, missing customer/header evidence, ambiguous references, amount/date discrepancies, and multiple source snapshots in `tests/test_pdf_matching.py`.
- [ ] T040 [P] [US1] Add CLI contract checks for explicit PDF selection, dry-run, reviewed-manifest approval, stale evidence, redacted reports, and exit codes in `tests/test_pdf_sample_cli.py`.
- [ ] T041 [US1] Add disposable-PostgreSQL integration checks for sample-table constraints, complete line provenance, transaction rollback, duplicate PDFs and snapshots, identical reruns, and preservation of existing `dbo.test_table` and canonical rows in `tests/integration/test_postgres_pdf_sample.py`.
- [ ] T042 [US1] Create a safe additive migration `migrations/005_pdf_sample.sql` for new `dbo.sample_invoice`, `dbo.sample_invoice_line`, and `dbo.sample_invoice_source` tables, enforcing approved invoice/line business-key uniqueness and foreign-key provenance without modifying existing objects; implement the definitions of `PdfMatchedInvoiceSample.sample_identity`, `PdfMatchedInvoiceSample.invoice_payload`, `PdfMatchedInvoiceSample.pdf_provenance`, `PdfMatchedInvoiceSample.source_row_version_ids`, `PdfMatchedInvoiceSample.verification_status`, and `PdfMatchedInvoiceSample.created_at` from `specs/001-bassit-billing-redevelopment/data-model.md` after T036 updates their destination.
- [ ] T043 [US1] Implement bounded PDF selection and text extraction in `import_bassit.py` with exact source-relative path, hash, page provenance, document classification, and review outcomes for no-text or unsupported PDFs.
- [ ] T044 [US1] Implement source matching in `import_bassit.py` using exact labeled account/invoice identifiers and staged `Smsa` rows; corroborate all line details, dates, and totals against PDF evidence and any source-backed `Smdt`/`Workmf` match, preserving `PdfMatchedInvoiceSample.pdf_provenance` and `PdfMatchedInvoiceSample.source_row_version_ids` from `specs/001-bassit-billing-redevelopment/data-model.md`.
- [ ] T045 [US1] Implement a redacted dry-run report and review manifest in `import_bassit.py` with candidate IDs, snapshot and source-row evidence, proposed business identity, explicit operator decisions, and `PdfMatchedInvoiceSample.verification_status` from `specs/001-bassit-billing-redevelopment/data-model.md`.
- [ ] T046 [US1] Revalidate approved manifest decisions, PDF bytes, staged row IDs, complete line counts, customer identity, approved business keys, and snapshot chronology at apply time in `import_bassit.py`; route stale, ambiguous, missing, or conflicting candidates to review.
- [ ] T047 [US1] Implement parameterized transactional inserts into the new sample tables in `import_bassit.py`, enforcing `PdfMatchedInvoiceSample.sample_identity`, `PdfMatchedInvoiceSample.invoice_payload`, `PdfMatchedInvoiceSample.source_row_version_ids`, and `PdfMatchedInvoiceSample.created_at` from `specs/001-bassit-billing-redevelopment/data-model.md`; preserve every source version and make duplicate invoice or line reruns no-ops.
- [ ] T048 [US1] Wire `--sample-pdf`, `--sample-review`, source/report paths, and explicit `--apply` into `import_bassit.py` according to the updated `specs/001-bassit-billing-redevelopment/contracts/importer-cli.md`, retaining dry-run as the default and forbidding fallback to canonical tables.
- [ ] T049 [US1] Run the focused PDF and disposable-PostgreSQL checks in `tests/test_pdf_sample.py`, `tests/test_pdf_matching.py`, `tests/test_pdf_sample_cli.py`, and `tests/integration/test_postgres_pdf_sample.py`; resolve failures before live data is written.
- [ ] T050 [US1] Dry-run `source_data/srd/INSR69598_PP02.pdf` and `source_data/srd/INSR67367_MNG.pdf` (or operator-selected substitutes) against staged `srd_data.dbo.source_row_version` rows; record safe match counts, unmatched cases, and review-manifest location in `specs/001-bassit-billing-redevelopment/quickstart.md` without logging customer or financial values.
- [ ] T051 [US1] After explicit review of T050 and successful T049, create only the approved new sample tables and apply verified samples to `srd_data.dbo` using `import_bassit.py`; record the run outcome without changing `dbo.test_table`, canonical tables, or existing source rows.
- [ ] T052 [US1] Repeat the T051 sample apply and verify one row per approved invoice identity, complete source-backed line detail, stable sample counts, unchanged preexisting data, and no duplicates in `specs/001-bassit-billing-redevelopment/quickstart.md`.

## Phase 4: Sample Polish

- [ ] T053 Update `specs/001-bassit-billing-redevelopment/quickstart.md` with the actual sample-table workflow, exact commands, verification results, review outcomes, and any unverified PDF mappings.

## Dependencies & Execution Order

### Phase Dependencies

- Phase 1 (Setup): no dependencies; establishes the CLI and runtime dependencies.
- Phase 2 (Foundational): depends on Phase 1 and blocks reconciliation work.
- Phase 3 (US1): depends on Phase 2. Snapshot/grain/key validation T020-T029 precedes canonical resolution and promotion T030-T032. Snapshot-wide validation T034-T035 does not block a bounded sample when the selected candidate has independently verified identity and chronology.
- Within US1, T036 reconciles the newly authorized sample-table target with the design. T037-T049 implement and validate the sample workflow; T050-T052 require reviewed, source-backed matches and never promote canonical data. Unresolved identity, chronology, or provenance blocks the affected candidate.
- Phase 4: T053 records the actual verified sample workflow and outcomes after T052.

### User Story Dependencies

- US1 is the only user story in the current plan and depends on all foundational inventory, reader, database, and migration work.
- US2 and US3 in `spec.md` are explicitly deferred phase-two web application scope and have no tasks in this phase-one backlog.

## Parallel Opportunities

- T009 depends on T008 because the canonical source-link table references source-row state.
- T012-T016 can be developed in parallel because each test task owns a separate test file; integration tests require the disposable PostgreSQL fixture.
- The DBF and Paradox reader validation in T012 and T013 is independent once the importer entry point and fixture conventions are established.
- T026 and T027 affect the same analysis document and must be performed sequentially.
- After T036 defines the shared sample interface and T037 provides the dependency, T038-T040 can be developed in parallel in separate test files; integration checks T041 require a disposable database.

## Parallel Example: User Story 1

```text
Task T012: DBF adapter tests in tests/test_dbf_reader.py
Task T013: Paradox adapter tests in tests/test_paradox_reader.py
Task T014: Identity and chronology tests in tests/test_identity_and_resolution.py
Task T015: Manifest and reporting tests in tests/test_manifest_and_reporting.py
```

For the PDF-backed increment, T038, T039, and T040 cover extraction, matching, and CLI behavior in separate test files after T036 establishes the contract.

## Implementation Strategy

### MVP First

1. Complete setup/foundations and inventory every snapshot without writing canonical data.
2. Complete T020-T029: prove table grain, invoice keys, header/detail links, snapshot chronology, and statement/PDF scope.
3. In parallel with remaining snapshot research, deliver the bounded PDF-backed sample increment T036-T052; load only separately reviewed examples into the newly created sample tables.
4. Only after mapping approval, complete US1 relationship checks and idempotent canonical promotion. Keep unsupported formats and unresolved identity, chronology, or relationship conflicts in review.

### Incremental Delivery

1. Deliver complete file accounting and dry-run reporting first.
2. Decode and validate supported DBF and Paradox table families, recording source provenance.
3. Verify source mappings, identities, chronology, and parent-child relationships.
4. Enable apply only for verified mappings, then confirm repeat-run idempotency in a disposable database before the live target.

## Notes

- Every task follows the checklist format: checkbox, sequential task ID, optional parallel marker, optional story label, and a concrete file path.
- `[P]` indicates tasks that can run independently on different files; US1 tasks include `[US1]` for traceability to the P1 story.
- The initial probe proves readability for the current collection and selected parsing only; it does not prove that all source files can be ingested into canonical billing tables.

## Remaining Gates

- T016 remains open because no disposable PostgreSQL test DSN is configured; do not run integration tests against `srd_data`.
- T022-T025 remain open until cross-snapshot header/detail keys, line grain, client linkage, snapshot chronology, and deduplication are validated.
- T028-T032 remain open until invoice/document exceptions, client foreign keys, canonical relationships, and promotion rules are approved.
- T034-T035 remain open because quickstart and dry-run results still describe only the original `srd` export.
- T036-T052 remain open until the new sample-table design is aligned, exact PDF/source matches are reviewed, and disposable integration checks pass; no permission to alter the unrelated `dbo.test_table` is assumed.