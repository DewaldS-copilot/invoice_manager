# Phase 1 Data Model

This is the proposed import/canonical model. Source-to-canonical field mappings and business keys must be verified against the complete supported Bassit tables before an apply run. The `Smsa` SQL sample is evidence for candidate invoice-line fields only; it does not establish the invoice header or global identity model.

## Schema Area

Use PostgreSQL schema `dbo` in database `srd_data` on server `srd_server`.

- **Import objects**: Import runs, file inventory, source-row versions, review issues, table mappings, and table-shaped raw copies for supported in-scope source tables. Preserve original field names and values where practical; add provenance columns rather than overwriting source meaning.
- **Billing objects**: Canonical, deduplicated records used by the later web phase. Enforce unique business identities and required foreign keys in PostgreSQL.

The `contributer` account can create databases and objects in `dbo`, but cannot create objects in `public` without a grant. The importer must not fall back to another schema unless a specific administrator-granted schema is explicitly configured.

## Entities

### ImportRun

- `run_id`: unique run identifier.
- `started_at`, `finished_at`: run timestamps.
- `mode`: `dry_run` or `apply`.
- `source_root`: configured source directory, not a stored credential.
- `status`: `running`, `completed`, `completed_with_review`, or `failed`.
- `file_count`, `row_count`, `promoted_count`, `review_count`, `error_count`: summary counts.
- **Rules**: A run is complete only after all discovered files have a recorded outcome. Dry-run must not mutate canonical records.

### SourceFile

- `source_file_id`: unique source-file record.
- `relative_path`: path relative to the configured source root.
- `content_hash`: cryptographic hash of the bytes read.
- `byte_size`, `extension`, `detected_type`, `table_family`: inventory/classification data.
- `filesystem_modified_at`: informational metadata; not trusted chronology by itself.
- `outcome`: `staged`, `unchanged`, `partial`, `review`, `excluded_companion`, `archived_document`, `unsupported`, or `failed`.
- **Rules**: Snapshot-relative path plus content hash identifies a processed file version. Keep the snapshot directory in `relative_path`; same-named tables from different exports are separate source versions. A companion file is associated with its logical table and is not imported as an independent row table.

### SourceRowVersion

- `source_row_version_id`: unique extracted source version.
- `source_file_id`: source-file version that produced this row.
- `table_name`, `row_locator`: source table and stable row locator (record number or equivalent).
- `legacy_key`: verified source identity, when present.
- `payload`: original typed/serialized values for traceability.
- `record_updated_at`, `backup_chronology`: optional values with recorded trust/parse status.
- `row_fingerprint`: normalized row content fingerprint for comparison, not a substitute for business identity.
- **Rules**: `(source_file_id, table_name, row_locator)` is unique. Preserve duplicate backup versions across snapshots; do not use `row_fingerprint` or physical row locator as a business key.

### SourceTableMapping

- `source_table`: verified Bassit table identity.
- `scope`: `billing`, `required_reference`, `out_of_scope`, or `unresolved`.
- `canonical_entity`: approved target entity, if mapped.
- `business_key_fields`, `relationship_fields`, `chronology_fields`: reviewed mappings from real table definitions.
- **Rules**: No canonical write is permitted for an unresolved table mapping. Sidecars are associated with a table family, not mapped as row data.

### ImportIssue

- `issue_id`: unique issue identifier.
- `run_id`, `source_file_id`, `source_row_version_id`: available provenance references.
- `category`: decode failure, schema mismatch, identity ambiguity, chronology conflict, invalid value, missing relationship, or unsupported format.
- `status`: `open`, `resolved`, or `dismissed_with_reason`.
- `safe_detail`: explanation with path/table/row locator and field name; do not include passwords or full financial/customer values in normal logs.
- **Rules**: Every extracted row not promoted must be attached to a reviewable issue or an explicit out-of-scope disposition.

### CanonicalClient and BillingReference

- Canonical records for client/customer and required billing reference data.
- `canonical_id`: stable internal identity.
- `legacy_aliases`: one or more verified legacy identifiers linked to the canonical record.
- Business fields: added only after the source-table mapping and type/range rules are reviewed.
- **Rules**: A unique constraint applies to each approved canonical identity. Conflicting or uncertain aliases remain in review rather than merging clients by display name alone.

### Invoice

- `invoice_id`: stable canonical identity.
- `legacy_aliases`: verified legacy invoice identifiers.
- `client_id`: required foreign key when the source relationship is validated.
- Business fields: header date, reference, status, and totals only where verified in source data.
- **Rules**: Do not synthesize a header from invoice lines. `Smdt.DB` is empty in the current `source_data/srd` snapshot, but dated snapshots contain readable `Smdt` data. Validate document type, row grain, and key uniqueness across snapshots before approving it as the canonical invoice-header source.

### InvoiceLine

- `invoice_line_id`: stable canonical identity or a verified composite key.
- `invoice_id`: required foreign key to a canonical invoice.
- Candidate source fields from `Smsa`: `Ainumber`, `CODE`, `REF`, `LINENO`, `LINETYPE`, `TYPE`, `DATE`, `TDATE`, `STCODE`, `DESC`, `QTY`, `SPRICE`, `SALES`, `VAMT`, and `VTOTAL`.
- **Rules**: Verify line grain, line identity, and invoice association across all snapshots before adding unique constraints. `(CODE, REF)` to `Smdt.(CODE, REF)` is a candidate header relationship, not yet an approved canonical key. Store quantities and money exactly; interpret empty/sentinel dates consistently and preserve original values in source versions.

### CanonicalSourceLink

- `canonical_entity_type`, `canonical_id`: canonical record identity.
- `source_row_version_id`: source version that supports or supplied the canonical values.
- `selection_reason`: newest trusted record date, newest trusted backup date, or reviewed resolution.
- **Rules**: Every canonical record can be traced to at least one source version; preserve competing versions and the reason a winner was selected.

## Verified Source Evidence

- `Smsa.DB`: 165 fields. The 111,046 extracted invoice lines use candidate fields including `Ainumber`, `CODE`, `REF`, `LINENO`, `LINETYPE`, `TYPE`, `DATE`, `TDATE`, `STCODE`, `DESC`, `QTY`, `SPRICE`, `SALES`, `VAMT`, and `VTOTAL`. Full invoice-header identity remains unverified.
- `Crct.DB`: 92 fields and candidate transaction headers/allocations.
- `Crca.DB`: 76 fields and candidate debtor/reference/balance data.
- `Crcontracts.DB`: 27 fields and candidate contract relationships.
- `Workmf.DB`/`Worktf.DB`: candidate matter/document data, with 40 and 14 fields respectively.
- `GLACC.DBF`/`OGLACC.DBF`: 67 fields and 1,620 active rows each; treat as candidates for required reference/chart or account data until field semantics are mapped.
- `Smdt.DB`: zero bytes in the current `source_data/srd` snapshot. Dated snapshots expose a consistent 200-field table with candidate `CODE`, `REF`, `DATE`, `INVOICEDATE`, `AMOUNT`, `TOTAL`, and `TOTALCURR1` fields. See `snapshot-relationship-analysis-2027-01-01.md`; mappings remain unapproved pending full snapshot/grain validation.

## Relationships and Promotion Rules

- An `ImportRun` accounts for many `SourceFile` records and `ImportIssue` records.
- A `SourceFile` produces zero or more `SourceRowVersion` records; a row version has at most one source-file origin.
- Multiple source-row versions can refer to one canonical identity. Only the winner is promoted, and all versions remain traceable.
- Snapshot copies of a business record remain separate `SourceRowVersion` evidence; canonical uniqueness is enforced only after a table-specific business key and row grain are approved.
- A `CanonicalClient` may relate to many invoices; an invoice may relate to many invoice lines. Enforce these relationships only after source fields and cardinality are verified.
- Stage the complete discovered file set before resolving canonical winners. Load parent/reference entities before dependent invoices and lines.
- Promote only rows with verified identity, supported values, and valid required relationships. Keep unresolved rows in the review set and report partial completion.
- Use database constraints and transactions so a failed promotion cannot leave a dependent invoice or line without its required parent.

## Proposed PDF-Matched Invoice Sample

The requested destination is the existing `srd_data.dbo.test_table`, not a canonical entity. On 2027-01-01 its only column was nullable `col1 bigint`. The `contributer` role can INSERT/UPDATE but is not the owner. Its present schema cannot store this sample. The following is a proposed additive extension, not an applied migration; owner approval and an authorized owner or role are prerequisites. Preserve `col1` and all existing rows. Reinspect the target immediately before DDL and apply.

### PdfMatchedInvoiceSample

- `sample_identity`: non-null, approved business identity derived from a verified customer/account namespace and invoice reference; do not use a PDF hash, source row locator, filename, or enumeration order as business identity. Enforce uniqueness for newly accepted samples with an owner-approved constraint/index that does not alter or invalidate preexisting rows.
- `invoice_payload`: non-null structured invoice data for inspection, including verified header fields and a complete ordered collection of matched invoice lines. Preserve quantities, money and dates exactly and retain source field semantics.
- `pdf_provenance`: non-null source-relative PDF path, file content hash, and page number(s); preserve separate evidence for additional PDFs matching the same business invoice.
- `source_row_version_ids`: non-empty collection of actual staged source-row identifiers, each resolvable to `SourceRowVersion.source_row_version_id`; include all supporting detail rows and any verified header/customer row. A JSON list alone is not referential integrity; validate every referenced row transactionally or use an owner-approved relational link table.
- `verification_status`: accepted only after operator review of exact identity, customer association, line count, relevant dates/totals and provenance; ambiguous, conflicting, missing-header, missing-customer, statement, unreadable and no-text cases remain in a review report and are not written as accepted samples.
- `created_at`: insertion timestamp. Existing `col1` values and preexisting rows are not changed; an inserted sample may leave `col1` null unless its meaning is separately approved.

**Transitions**: discovered -> extracted -> candidate -> verified or review/failed. Verified candidates can be applied only after the target/schema gate and disposable-database tests pass. Repeated evidence for the same approved sample identity must not add another invoice sample or silently overwrite conflicting data. Additional evidence may be linked only under an explicitly tested transactional policy.

**Approval and scope**: This test record does not establish a canonical `Invoice` or `CanonicalClient` identity. `Smsa(CODE, REF)` and a PDF account/reference are candidate evidence, not automatically approved keys. Cross-snapshot versions remain separate source evidence, and no customer or invoice is promoted merely because a PDF token appears in a row.