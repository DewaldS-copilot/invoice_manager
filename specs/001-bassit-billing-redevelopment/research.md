# Research: Phase 1 Bassit Data Import

**Scope**: Phase 1 only: inspect the local Bassit file collection and create a safe, repeatable import into PostgreSQL server `srd_server`, database `srd_data`, schema `dbo`. Phase 2 web application work is excluded.

## Decisions

### Importer runtime and database driver

**Decision**: Use a standalone Python CLI. Reuse the existing DBF parser and its explicit decimal/date conversion where suitable; use the installed `pypxlib` reader for Paradox tables; add Psycopg 3 as the PostgreSQL driver.

**Rationale**: The repository already uses Python for source inspection, and the workspace `.venv` contains `pypxlib` and Psycopg 3. The root/global interpreter differs from the workspace interpreter, so the importer declares pinned dependencies and preflights the target before writing.

**Alternatives considered**: Continue exporting SQL text and running it manually; rejected because current exports are samples and provide no atomic source manifest, deduplication, or relationship enforcement. Use a new language/runtime; rejected because it would duplicate the existing parsers and add setup friction for the requested local script.

### File inventory and format handling

**Decision**: Inventory every discovered file by relative path, size, hash, type, and outcome. Treat `.DB`/`.DBF` as candidate table data, group Paradox index/sidecar files (`.PX`, `.XG*`, `.YG*`, `.MB`, and related companion extensions) with their table, and classify PDFs, text, batch files, and unknown types explicitly. Load only verified billing/invoice tables and required related tables.

**Rationale**: The source tree contains ten exports with roughly 30,000 files and multiple file families. The initial probe covered only `source_data/srd`; the dated snapshots provide alternate table versions and repair some currently empty/corrupt files. File-size/page-alignment checks are not proof that a Paradox table is valid. PDFs are archived documents, not structured database rows.

**Alternatives considered**: Treat every file as a separate table; rejected because sidecars are indexes/metadata, not logical row sets. Skip unrecognized files silently; rejected because it would violate complete accounting for discovered files. Parse PDF contents into invoice tables; rejected because signatures and names do not prove a reliable record mapping.

### Source evidence, canonical data, and idempotency

**Decision**: Keep an import manifest and immutable source-row versions with file hash, relative path, table, row locator, extracted values, and available chronology. Use database uniqueness constraints and deterministic merge rules for canonical billing entities. A matching path and hash may be skipped only after a successful prior processing record; changed file contents create a new source version.

**Rationale**: The probe emits raw SQL but omits row-level provenance, stable keys, conflict tracking, and production uniqueness constraints. A hash alone cannot identify business records across differently named backups; both source identity and business identity are needed.

**Alternatives considered**: Replace target tables on each run; rejected because it loses reviewed changes and source history. Upsert directly from the latest file encountered; rejected because file enumeration/processing order is not reliable chronology.

### Golden-record selection and validation

**Decision**: Prefer a trustworthy record-update timestamp; otherwise use a reliable backup chronology. Preserve all conflicting versions. If identity, chronology, or a required relationship cannot be determined, mark the record for review and do not promote it as canonical data. Stage a complete source set before resolving winners so backup order cannot determine results.

**Rationale**: The specification requires newest reliable data and prohibits silent guesses. The existing `Smsa` sample's `(CODE, REF)` grouping is a candidate only; it is not verified as a globally unique invoice key, and `Smdt` invoice-header data is reported empty in the sample SQL.

**Alternatives considered**: Let PostgreSQL `ON CONFLICT` keep the last processed row; rejected because processing order can select stale or arbitrary values. Merge field-by-field using non-null values; rejected as a default because it can combine values from different snapshots into a record that never existed.

### Credential handling

**Decision**: Read `server`, `database`, `username`, `password`, and `port` from `C:\src\creds\credentials_postgress.txt`. Target server `srd_server`, database `srd_data`, and schema `dbo`. Keep the file external to the repository, never print or log values, fail preflight if required fields are absent, and verify `dbo` privileges instead of assuming superuser access.

**Rationale**: A label-only inspection of the corrected file confirmed the three required connection fields without displaying their values. Reading this known local file directly matches the user's requested setup and avoids copying secrets into source code, commands, or generated artifacts.

**Alternatives considered**: Hard-code connection details; rejected because it exposes secrets and prevents safe sharing. Put a password on a command line; rejected because it may be retained in shell history or process listings. Silently fall back to a superuser; rejected because it grants unnecessary privilege.

### Write safety and testing

**Decision**: Default to dry-run/validation, with an explicit `--apply` write flag. Validate source completeness and database target before creating schema or promoting data. Use `unittest` fixtures for parsers and a disposable PostgreSQL schema/database for integration tests.

**Rationale**: This is production billing data, and the user already has a live local PostgreSQL service. Dry-run supports discovery and reconciliation before first write. Standard-library tests avoid adding a test framework to a repository with no existing dependency configuration.

**Alternatives considered**: Write on every invocation; rejected because a mistyped input or database target could mutate production data. Test only with mocks; rejected because PostgreSQL constraints, transaction boundaries, and rerun behavior need integration coverage.

## Local Evidence

- `probe_source_data.py` has a DBF parser, explicit DBF value conversions, optional `pypxlib` integration, and a limited `Smsa` line-sample exporter. It is a probe, not a production loader.
- `postgresql_probe/Smsa.sql` is a limited invoice-detail sample. Its statement that `Smdt` is empty applies only to the current `source_data/srd` export.
- `postgresql_probe/GLACC.sql` and `OGLACC.sql` are DBF export examples, not canonical billing schemas.
- A snapshot inventory found ten exports, 30,398 files and approximately 4.59 GB overall. The prior PostgreSQL staging covers only the original 3,562-file `source_data/srd` export. The source data directory is ignored by Git.
- Local runtime: Python 3.15.2; the workspace `.venv` contains `pypxlib 2.5` and Psycopg 3.3.11, both declared in `requirements.txt`. `probe_source_data.py` remains a probe; `import_bassit.py` performs streaming raw staging.
- Live target: PostgreSQL 18.6, server `srd_server`, database `srd_data`, schema `dbo`; VS Code profile `Connection to SRD Data` is the only connection used by this project.
- `contributer` can create databases and objects in `dbo`, but cannot create objects in `public`.
- Original `srd` probe baseline: 3,562 files/528,533,114 bytes; 530 non-empty Paradox candidates and one zero-byte `.DB`; 499 readable PDF signatures; 2 DBF tables; 111,046 invoice-detail rows across 55,101 `Smsa.DB` references.
- GLACC and OGLACC each contain 1,620 active DBF rows and 67 fields. `Smdt.DB` is zero bytes only in the current `srd` export; readable 200-field Smdt files occur in dated snapshots.

## Exploratory Relationship Evidence

On 2027-01-01, one representative `Smsa` invoice group was selected by highest line count. It contained 76 invoice-detail rows. Its `CODE` matched exactly one staged `Workmf.Debtorcode`/`Invoicenumber` row on both fields; that row's `Invoiceamount` equaled the sum of `Smsa.SALES`, and its `Invoicedate` matched an `Smsa.DATE` or `TDATE`. The invoice and debtor identifiers and financial values are intentionally omitted from this report.

An aggregate check over all 55,101 distinct `Smsa` `(CODE, REF)` invoice groups found 625 distinct `CODE` values. All 625 also occur in `Workmf.Debtorcode`. `Workmf.Invoicenumber` matched 52,948 distinct `Smsa.REF` values; 52,932 groups matched both `REF`/`Invoicenumber` and `CODE`/`Debtorcode` in exactly one `Workmf` composite row. Sixteen references matched a Workmf invoice number with a different debtor code; 2,153 references did not match a Workmf invoice number. No matched reference mapped to multiple Workmf debtor codes in this comparison. A single debtor code occurs on 5,510 Workmf rows, so it is not unique as a Workmf row key.

Among 60 key-like fields inspected across 21 candidate tables in the staged `srd` export, candidate matches were found on `Workmf.Debtorcode` and `Workmf.Invoicenumber`; a selected invoice's `Ainumber` did not match candidate header fields. This is preliminary `srd`-only evidence and does not establish Workmf as the canonical invoice header.

The additional snapshot comparisons, `Smsa`/`Smdt` header-detail evidence, Workmf exceptions, line-grain candidates, decoder outcomes, and screenshot interpretation are recorded in [snapshot-relationship-analysis-2027-01-01.md](./snapshot-relationship-analysis-2027-01-01.md). In the tested snapshots, `(CODE, REF)` provides a unique same-snapshot Smdt header match for every `Smsa.TYPE='IN'` invoice group, and Smdt totals/dates corroborate the details. These findings do not replace validation across all snapshots or approve a canonical mapping. Keep table scopes unresolved until key, grain, chronology, and integrity checks are complete.

## Phase-0 Resolution

There are no remaining implementation-choice clarifications. Exact Bassit table schemas, identities, chronology, and relationship mappings are discovery outputs required before canonical writes; the safe behavior for any unresolved record is already defined as review-only, so the importer does not guess.

## PDF-Matched Test-Table Sample Research

**Decision**: Add a bounded, operator-selected PDF matching workflow using `pypdf` and the existing staged source records. Proposed output is one verified invoice sample per approved business identity in the existing `srd_data.dbo.test_table`, separate from canonical billing tables. PDF extraction is a discovery and corroboration source; it does not by itself approve a production mapping.

**Evidence**: Exploratory `pypdf` 7.4.2 extraction from the original 499 PDF files yielded text for 498. A separate 12-file sample yielded text for 11. One examined invoice PDF matched two staged `Smsa` rows and one `Workmf` row, with item descriptions and codes corroborating the PDF. These counts are exploratory, not proof that all candidate token matches are invoices or uniquely identify customers. The current `srd/Smdt.DB` is empty; recovered dated `Smdt` snapshots are not yet staged.

**Target compatibility**: On 2027-01-01 the live `dbo.test_table` had only nullable `col1 bigint` and zero rows. The connected `contributer` role had INSERT/UPDATE but was not the table owner. The single column cannot preserve invoice content, line details, or provenance. The design therefore requires explicit owner approval and authorized additive DDL before apply; recheck current schema and data at execution time and never overwrite, drop, truncate, rename, or repurpose existing rows or `col1`.

**Rationale**: A small test-only destination lets an operator inspect matched source-backed invoice examples without relaxing canonical promotion gates. Exact labeled identifiers, matched line detail and totals, original PDF and source-row provenance, and explicit review are needed before accepting a sample. Trusted snapshot chronology must be established before choosing among conflicting source versions.

**Alternatives considered**: Store only an invoice number in `col1`; rejected because it omits invoice data, line details, provenance, and a validated idempotency key. Drop/recreate or silently redirect the existing table; rejected because it changes the requested target and risks user data. Insert directly into canonical client/invoice tables from substring matches; rejected because keys and relationships are unapproved. Automatically OCR no-text documents; deferred to a separately approved implementation because OCR is not needed to validate a text-readable sample and creates additional uncertainty.