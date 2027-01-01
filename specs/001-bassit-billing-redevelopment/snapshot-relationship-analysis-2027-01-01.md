# Snapshot Relationship Analysis

**Analysis date**: 2027-01-01  
**Scope**: Read-only review of the Bassit export snapshots under `source_data` and the supplied image at `source_data/screenshots/invoice sample.PNG`. No source files or database rows were modified.

## Snapshot Inventory

`source_data` contains ten exports: the current `srd` folder and nine folders under `other srd files`. Together they contain 30,398 files (approximately 4.59 GB). Repeated table families are snapshots, not independent business datasets.

| Export | Files | `.DB` / `.DBF` table files | `Smsa` rows | `Smdt` rows | `Workmf` rows |
|---|---:|---:|---:|---:|---:|
| `srd` | 3,562 | 533 | 113,051 | 0; zero-byte file | 85,313 |
| `other srd files/FEB 2016 Data` | 3,525 | 531 | 69,334 | 65,228 | 62,851 |
| `other srd files/srd files` | 3,562 | 533 | 113,051 | 0; zero-byte file | 85,313 |
| `other srd files/srd 20190101` | 2,903 | 516 | 54,370 | 49,565 | 54,099 |
| `other srd files/srd 20190103` | 3,105 | 522 | 85,872 | 84,321 | 73,626 |
| `other srd files/SrdBup` | 2,903 | 516 | 54,370 | 49,565 | 54,099 |
| `other srd files/SrdNew` | 3,065 | 531 | 54,703 | 49,885 | 54,262 |
| `other srd files/Temp` | 2,955 | 520 | 54,370 | 49,565 | 54,099 |
| `other srd files/Test` | 4,798 | 656 | 54,370 | 49,565 | 54,099 |
| `other srd files/workmf20191008` | 20 | 3 | absent | absent | 76,147 |

The `Smsa`, `Smdt`, and `Workmf` schemas are consistent across the readable snapshots at 165, 200, and 40 fields respectively. Counts alone do not prove completeness or chronology. Folder names such as `SrdNew`, `Temp`, and `Test` are not trusted timestamps without corroboration.

## Invoice Header and Detail Evidence

Invoice detail groups use `Smsa.TYPE = 'IN'` and candidate group key `(CODE, REF)`. In both same-export comparisons below, every invoice group matched exactly one `Smdt` row on `(CODE, REF)`.

| Same-export snapshot | `Smsa` invoice groups | Unique `Smdt` composite matches | `Smdt.DATE` matches detail `DATE` / `TDATE` | `Smdt.TOTAL` equals sum of `Smsa.SALES` | `Smdt.TOTALCURR1` equals sum of `Smsa.VTOTAL` |
|---|---:|---:|---:|---:|---:|
| `srd 20190103` | 48,192 | 48,192 | 48,192 | 48,192 | 48,192 |
| `FEB 2016 Data` | 38,276 | 38,276 | Not checked in this pass | Not checked in this pass | Not checked in this pass |

`Smdt` also contains document groups without `Smsa` invoice details: 36,129 in `srd 20190103`. Thus `(CODE, REF)` is a strong candidate invoice-header key, but document type/scope and uniqueness still need validation across snapshots.

For `srd 20190103`, 46,274 of 48,192 `Smsa` invoice groups also matched one `Workmf` row on `(Debtorcode, Invoicenumber)`. All comparable `Workmf.Invoicedate` values matched a detail date; 45,379 `Workmf.Invoiceamount` values matched summed `Smsa.SALES`. In FEB 2016, 36,730 groups matched `Workmf`; dates matched for all, while 35,910 amounts matched. This supports `Workmf` as a supplemental debtor/matter association, not the primary invoice header. The unmatched and amount-mismatch populations need classification.

## Detail Grain and Key Candidates

For one representative 76-line `Smsa` invoice group from the staged current `srd` export, all 76 `Ainumber` values and all 76 `LINENO` values were distinct, and `Ainumber` did not equal `LINENO`. This is insufficient to select a line primary key. Candidate identity remains `(CODE, REF, Ainumber)` or `(CODE, REF, LINENO)` until collisions, nulls, and consistency across snapshots are measured. A physical row locator is provenance, not a business key.

For snapshot-safe ingestion, raw row identity remains `(snapshot-relative source path, content hash, table family, physical row locator)`. Do not discard duplicate rows across snapshots. Canonical uniqueness must use a separately validated business key while preserving all contributing source versions.

## PDF Example

The supplied image is visibly titled **STATEMENT**, not invoice. It shows issuer and customer address blocks, a statement date/page, account number, detail columns for reference/date/description/amount, aging buckets from current through 180 days, and a balance due. This is evidence for a statement PDF workflow; it does not define the layout or required fields for an invoice PDF. Confirm whether the target is invoice PDFs, statement PDFs, or both.

## Damaged and Incomplete Tables

- `Smdt.DB` is zero bytes in `source_data/srd` and its duplicate `other srd files/srd files`, but readable in dated snapshots above. Header data can be recovered from those snapshots.
- `PRBATCH.DB` and `Sfsystem.db` are 4 KB stubs that fail decoding across the snapshots checked; no repaired variant was found.
- `Crct.DB` and `Crca.DB` are generally 4–8 KB stubs with zero readable rows. `Temp` variants expose different field counts but still yield no rows.
- `Thumbs.db` is an invalid Windows thumbnail database in the current and duplicate `srd` folders.
- `Sttfexport.DB` has ten rows in snapshots but strict CP1252 decoding fails on a text field; the importer's tagged text fallback can decode it, but the encoding remains a review note.

## Conclusions and Gates

1. The alternate exports repair the current `Smdt` header gap and strongly support `Smsa(CODE, REF) -> Smdt(CODE, REF)` within the tested snapshots.
2. The invoice-line grain and primary key are not yet established; test `Ainumber` and `LINENO` across every relevant snapshot and quantify nulls, duplicates, and collisions.
3. Keep `Workmf` as a secondary debtor/matter relation. Reconcile its unmatched and amount-mismatch groups; do not substitute it for `Smdt` headers.
4. Define snapshot chronology and business identity before canonical selection. Preserve every raw version; do not let traversal order, folder labels, or filesystem timestamps select a canonical winner.
5. Keep table mappings unresolved until grain, keys, referential integrity, snapshot lineage, and decode outcomes are validated. Do not promote invoice data from exploratory joins alone.