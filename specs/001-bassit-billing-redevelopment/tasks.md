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

- [X] T003 Implement recursive inventory in `import_bassit.py`, recording each file's `SourceFile.relative_path` and `SourceFile.content_hash` as defined in `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T004 Classify document, unsupported, failed, and companion outcomes in `import_bassit.py` using `SourceFile.outcome` and `SourceFile.table_family` from `specs/001-bassit-billing-redevelopment/data-model.md`; group Paradox sidecars with their table instead of treating them as row files.
- [X] T005 Reuse and adapt the validated DBF parsing behavior from `probe_source_data.py` in `import_bassit.py` so DBF field types, deleted-row handling, and row locators are retained.
- [X] T006 Implement Paradox table decoding in `import_bassit.py` with `pypxlib`; distinguish decoded, empty, and unreadable tables, and do not treat page alignment as successful decoding.
- [X] T007 Add credential-file parsing, secret redaction, and target preflight in `import_bassit.py`; require the configured `srd_server`/`srd_data`/`dbo` target and default to non-mutating behavior.
- [X] T008 [P] Create source-state DDL in `migrations/001_phase1_source_state.sql`, enforcing `ImportRun.mode` and `ImportRun.status`, `SourceFile.relative_path` plus `SourceFile.content_hash` version identity and `SourceFile.outcome`, `SourceRowVersion.source_file_id`/`table_name`/`row_locator` uniqueness, `SourceTableMapping.scope`, and `ImportIssue.category`/`status` as defined in `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T009 [P] Create canonical billing DDL in `migrations/002_phase1_billing.sql`, enforcing `CanonicalClient.canonical_id` and `legacy_aliases`, required `Invoice.client_id`, required `InvoiceLine.invoice_id`, and `CanonicalSourceLink.source_row_version_id`/`selection_reason` as defined in `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T010 Add migration execution in `import_bassit.py` so DDL runs only with explicit `--apply`, targets `srd_data.dbo`, and rolls back failed transactions.
- [X] T011 Add safe human-readable and machine-readable report output in `import_bassit.py`, including a file outcome for every discovered path without secrets or full customer/financial payloads.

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

- [X] T017 [US1] Analyze and record source-table field schemas in `import_bassit.py`; keep all 531 `SourceTableMapping.scope` values unresolved because business keys, relationships, and chronology are not verified, as defined in `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T018 [US1] Stage each decoded row with `SourceRowVersion.source_file_id`, `table_name`, `row_locator`, payload, chronology status, and fingerprint in `import_bassit.py`, preserving the uniqueness rule from `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T019 [P] [US1] Record anonymized evidence for one 76-line invoice and the aggregate `Smsa.CODE`/`Smsa.REF` comparisons with `Workmf.Debtorcode`/`Workmf.Invoicenumber` in `specs/001-bassit-billing-redevelopment/research.md`, without including identifiers or financial values.
- [X] T020 [US1] Inventory all ten export snapshots, file totals, paths, and candidate table families in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [X] T021 [P] [US1] Compare `Smsa`, `Smdt`, `Workmf`, `Crct`, and `Crca` schema fingerprints, row counts, and basic decode outcomes across snapshots in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T022 [US1] Validate the invoice-header/detail join across every relevant snapshot using candidate `Smsa.CODE`/`Smsa.REF` and `Smdt.CODE`/`Smdt.REF`; test document types, one-header cardinality, unmatched groups, `Smdt.DATE`, and amount-total invariants in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T023 [US1] Establish `Smsa` invoice-line grain and candidate primary key by measuring nulls, duplicate collisions, and stability of `Ainumber` and `LINENO` within and across snapshots in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T024 [US1] Validate `Workmf` as a supplemental debtor/matter relationship, not a presumed invoice header, by reconciling composite-key coverage, duplicate grain, and amount/date exceptions against same-snapshot `Smdt` in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T025 [US1] Define snapshot chronology and cross-snapshot deduplication rules in `specs/001-bassit-billing-redevelopment/data-model.md`, preserving every `SourceRowVersion` while selecting canonical business rows only by approved keys and trusted chronology.
- [X] T026 [P] [US1] Inspect `source_data/screenshots/invoice sample.PNG` and document its statement fields plus the unresolved invoice-PDF versus statement-PDF scope in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [X] T027 [US1] Compare decoder outcomes for `PRBATCH`, `Sfsystem`, `Thumbs`, `Crct`, `Crca`, and `Sttfexport` across snapshots, recording recoverable versus persistent failures in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T028 [US1] Reconcile invoice groups without an exact same-snapshot `Smdt` header and classify extra headers without `Smsa` details as non-invoice, out-of-scope, orphan, or review in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md`.
- [ ] T029 [US1] Identify the client/customer source and validate debtor/client foreign-key candidates independently of `Workmf` matter rows in `specs/001-bassit-billing-redevelopment/data-model.md`.
- [ ] T030 [US1] Resolve duplicate source versions in `import_bassit.py` using approved snapshot chronology; preserve ambiguous dates and identities as `ImportIssue` records instead of selecting by processing order.
- [ ] T031 [US1] Validate required parent relationships in `import_bassit.py` after key approval, enforcing `Invoice.client_id` and `InvoiceLine.invoice_id` from `specs/001-bassit-billing-redevelopment/data-model.md` and reporting orphans.
- [ ] T032 [US1] Promote only records whose snapshot, grain, primary key, and foreign-key mappings are approved; preserve `CanonicalSourceLink.source_row_version_id` and `selection_reason` from `specs/001-bassit-billing-redevelopment/data-model.md`.
- [X] T033 [US1] Implement complete dry-run and explicit `--apply` execution in `import_bassit.py`, including repeat-run handling and contract exit codes from `specs/001-bassit-billing-redevelopment/contracts/importer-cli.md`.

## Phase 4: Polish & Cross-Cutting Concerns

**Purpose**: Document the verified source limits and confirm the full read-only workflow before any production promotion.

- [ ] T034 [P] Update `specs/001-bassit-billing-redevelopment/quickstart.md` with all ten snapshots, the original-srd-only staging boundary, invoice/statement output scope, and the approved relationship evidence.
- [ ] T035 Run the complete read-only inventory and dry-run across all ten snapshots; record per-snapshot file outcomes, row counts, mapping exceptions, and duplicate-grain findings in `specs/001-bassit-billing-redevelopment/snapshot-relationship-analysis-2027-01-01.md` without canonical writes.

## Dependencies & Execution Order

### Phase Dependencies

- Phase 1 (Setup): no dependencies; establishes the CLI and runtime dependencies.
- Phase 2 (Foundational): depends on Phase 1 and blocks reconciliation work.
- Phase 3 (US1): depends on Phase 2; snapshot/grain/key validation tasks T020-T029 must precede duplicate resolution, relationship constraints, and canonical promotion.
- Phase 4 (Polish): T034-T035 depend on the expanded snapshot analysis; the full snapshot dry-run must remain non-mutating until the cross-snapshot deduplication policy is approved.

### User Story Dependencies

- US1 is the only user story in the current plan and depends on all foundational inventory, reader, database, and migration work.
- US2 and US3 in `spec.md` are explicitly deferred phase-two web application scope and have no tasks in this phase-one backlog.

## Parallel Opportunities

- T008 and T009 can be implemented in separate migration files after the schema contract is agreed.
- T012-T016 can be developed in parallel because each test task owns a separate test file; integration tests require the disposable PostgreSQL fixture.
- The DBF and Paradox reader validation in T012 and T013 is independent once the importer entry point and fixture conventions are established.
- T026 screenshot review and T027 corruption comparison can proceed independently of invoice key analysis.

## Parallel Example: User Story 1

```text
Task T012: DBF adapter tests in tests/test_dbf_reader.py
Task T013: Paradox adapter tests in tests/test_paradox_reader.py
Task T014: Identity and chronology tests in tests/test_identity_and_resolution.py
Task T015: Manifest and reporting tests in tests/test_manifest_and_reporting.py
```

## Implementation Strategy

### MVP First

1. Complete setup/foundations and inventory every snapshot without writing canonical data.
2. Complete T020-T029: prove table grain, invoice keys, header/detail links, snapshot chronology, and statement/PDF scope.
3. Only after mapping approval, complete US1 relationship checks and idempotent canonical promotion.
4. Keep unsupported formats and unresolved identity, chronology, or relationship conflicts in review; do not enable canonical promotion until the expanded dry-run is reviewed.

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