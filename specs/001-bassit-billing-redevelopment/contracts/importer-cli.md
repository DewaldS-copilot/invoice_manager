# Importer CLI Contract

This contract describes the phase-one operator interface. The importer exists; canonical promotion and the PDF sample mode below are not implemented.

## Invocation

```text
python import_bassit.py [--source-dir PATH] [--server NAME]
                        [--database NAME] [--schema NAME]
                        [--credentials-file PATH] [--report-dir PATH]
                        [--apply]
```

- `--source-dir PATH`: recursively inventory this directory; defaults to `source_data` beside the script.
- `--server NAME`: PostgreSQL target server; defaults to `srd_server` and can validate against the credentials file.
- `--database NAME`: PostgreSQL target database; defaults to `srd_data` and can validate against the credentials file.
- `--schema NAME`: import schema; defaults to `dbo`.
- `--credentials-file PATH`: local text file containing `server`, `database`, `username`, `password`, and `port`. Never support passwords as command-line arguments or print credential values.
- `--report-dir PATH`: directory for run summaries and review issues; default is a per-user local application-data directory outside the repository and source directory.
- `--apply`: permit writes to the selected database. Without it, the command validates and reports but does not mutate database state.
- `--help`: display usage and exit without reading source rows or connecting for writes.

## Processing Behavior

1. Preflight source directory, runtime dependencies, target database, and required permissions before writing.
2. Inventory all nested files and associate Paradox companion/index files with logical table families.
3. Decode supported table files and record file/row provenance. Classify documents, sidecars, unsupported types, and read failures explicitly.
4. Stage the complete source set, validate mappings and identities, resolve only conflicts with trustworthy chronology, then check required relationships.
5. In dry-run, report intended outcomes without canonical writes. In apply mode, use transactions and database uniqueness/foreign-key constraints.
6. Skip only a previously successful file version with the same path and content hash. Re-evaluate changed file versions and all relevant competing backups.
7. Preflight and use `srd_data.dbo`; verify that `contributer` can create and modify objects there and never fall back to `public`.

## Output and Exit Status

- Human-readable summary includes run mode, discovered/decoded/unchanged/partial/unsupported counts, promoted rows, review items, and failures.
- Machine-readable report includes relative file path, hash, type, outcome, table/row locator where applicable, and safe issue category. Do not include passwords or full customer/financial row payloads.
- Exit `0`: complete with no unresolved import issues; a clean dry-run is also `0`.
- Exit `2`: command completed but has review items, partial files, or unsupported content that needs operator attention.
- Exit `1`: fatal preflight, connection, schema, or execution failure; no success is reported.

## Safety Guarantees

- No database mutation without `--apply`.
- No secret values in command-line arguments, logs, or reports.
- No database creation or object creation outside `srd_data.dbo`.
- No arbitrary winner based on file traversal or processing order.
- No canonical promotion when identity, chronology, or a required relationship is unresolved.
- Rerunning the same successful source set does not create duplicate canonical records.

## Proposed PDF Sample Mode (Not Implemented)

This mode is a design target; existing `import_bassit.py` does not yet accept these options.

```text
python import_bassit.py --sample-pdf PATH [--sample-pdf PATH ...]
                        [--source-dir PATH] [--credentials-file PATH]
                        [--report-dir PATH] [--sample-review PATH] [--apply]
```

- Repeating `--sample-pdf` selects a bounded set of local PDF files. Resolve each path within the configured source root and record its relative path and content hash. Do not use a filename as invoice identity.
- Without `--apply`, extract embedded text and report classified candidate matches without database mutation. Write a review manifest outside the source tree with opaque candidate IDs, PDF hashes, staged source-row IDs, proposed identity, validation results, and explicit pending decisions; do not include full customer/financial values. A statement, unreadable or encrypted PDF, no-text page, missing required source record, conflicting version, or ambiguous identity receives a review/failed outcome; it is not silently discarded or accepted as an invoice.
- Match labeled account/invoice identifiers to exact staged source values and corroborate date, totals, and complete line detail. Review and approve customer identity and an invoice business key before accepting a candidate; generic substring/token co-occurrence is insufficient.
- `--sample-review PATH` identifies the operator-reviewed manifest. `--apply` requires this file, explicitly approved candidates, owner-approved additive `dbo.test_table` schema/uniqueness support, privilege checks, and successful disposable-database tests. Recompute PDF hashes, source-row references, identity and validation results before writing; reject stale or unapproved candidates. The default destination is exactly `srd_data.dbo.test_table`; no fallback table/schema or canonical promotion is allowed.
- Perform approved inserts transactionally and parameterize all values. Do not alter existing rows or `col1`; never drop, truncate, rename, or replace the table. Repeat runs and alternate PDFs/snapshots for the same approved business identity must not create duplicate sample invoices. Changed or conflicting evidence requires review rather than overwrite.
- Report counts for selected, verified, applied, unchanged, review, no-text, and failed documents plus safe provenance. Never print secrets or full customer/financial values. Exit 0 for clean completion, 2 for review items, and 1 for failed preflight or transaction; an unavailable/unauthorized destination is a fatal error, not success.