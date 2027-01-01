# Feature Specification: Bassit Billing Redevelopment

**Feature Branch**: `feature-data-stuff`

**Created**: 2027-01-01

**Status**: Draft

**Input**: User description: Replace the billing and invoice workflows currently used from Bassit in two phases: reconcile legacy data files into a reliable billing datastore, then provide a web application for authorized users to manage billing records, create invoice templates, and produce printable invoices.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Reconcile legacy billing data (Priority: P1)

A data operator processes the available Bassit data files so the organization can start from a complete, deduplicated, and referentially sound billing dataset before relying on the replacement system.

**Why this priority**: The web application depends on trusted client and invoice data. Incorrectly duplicated or linked financial records would undermine every later workflow.

**Independent Test**: Process a representative set of legacy files, inspect the imported clients and billing records and their relationships, then process the same files again and confirm the resulting data is unchanged and no duplicate business records appear.

**Acceptance Scenarios**:

1. **Given** a supported source file containing identifiable client and invoice records, **When** an operator processes it, **Then** the file is accounted for and its valid records are available in the billing dataset with their source provenance.
2. **Given** multiple backups containing duplicate or conflicting versions of a record, **When** the operator processes all backups, **Then** the newest reliably dated values become the canonical record and unresolved conflicts are reported for review instead of being silently chosen.
3. **Given** a previously processed set of files, **When** the same set is processed again, **Then** no duplicate records are created and unchanged canonical values remain unchanged.
4. **Given** a record that refers to a missing or invalid related record, **When** its source file is processed, **Then** it is reported for correction and is not added as production data with a broken relationship.

---

### User Story 2 - Review and update billing records (Priority: P2)

An authorized user signs in, finds a client or invoice, changes its billing data, reviews the values, and explicitly submits the changes.

**Why this priority**: Replacing the legacy workflow requires users to work with current billing data, not only import it. Explicit submission gives users control over when edits are saved.

**Independent Test**: Sign in as an authorized user, open a known invoice, change a field, submit, and verify that the saved value is shown after reopening the invoice. Confirm that invalid input or a failed save does not falsely appear successful.

**Acceptance Scenarios**:

1. **Given** an authorized user and an existing invoice, **When** the user searches for and opens it, **Then** the invoice and its related client information are displayed for review.
2. **Given** an open invoice with valid edits, **When** the user selects submit, **Then** the changes are saved, a clear confirmation is shown, and the user remains in the current workflow.
3. **Given** an edit with invalid values or a save that cannot complete, **When** the user submits, **Then** the user receives a clear error, the unsaved input is retained where possible, and no success is reported.
4. **Given** an application user without permission to change a record, **When** that user attempts to submit an edit, **Then** the change is refused and the record remains unchanged.

---

### User Story 3 - Create a template and print an invoice (Priority: P3)

An authorized user creates or updates an invoice template, adds a logo, maps template fields to available billing data, previews the result, and uses the template to produce a printable invoice PDF.

**Why this priority**: Printing invoices is the primary existing use of Bassit's billing features, and user-managed templates let the organization retain its invoice presentation without requiring a full legacy-system replacement.

**Independent Test**: Create a template with a logo and representative field mappings, preview it against a known invoice, produce a PDF, and verify that the printed values and layout match the saved invoice and template.

**Acceptance Scenarios**:

1. **Given** an authorized user, **When** the user creates or edits a template, **Then** the user can arrange invoice content, add a logo, and map displayed fields to available client or invoice data.
2. **Given** a template with missing or invalid field mappings, **When** the user previews or attempts to use it, **Then** the missing or invalid mappings are identified before a misleading invoice is produced.
3. **Given** a valid saved template and invoice, **When** the user selects the template and requests a PDF, **Then** a printable PDF is produced using the invoice's saved data and the selected template.
4. **Given** an incomplete invoice or an unavailable logo, **When** the user previews or generates its PDF, **Then** the user is shown what needs attention and can correct it without losing the template or invoice edits.

### Edge Cases

- Multiple source files contain different values for the same business record, but their dates are missing, tied, or cannot be compared reliably.
- A source file is unreadable, has an unsupported format, or contains only some valid records.
- A record has no stable identity, duplicates another record under a different legacy identifier, or refers to a missing related record.
- A later-processed backup is older than a backup already processed.
- Two users edit the same invoice before either submits their changes.
- A user submits invalid values, loses connectivity during submission, or closes the page with unsaved changes.
- A template references a field that is unavailable, has no value, or is incompatible with the expected display format.
- A logo is missing or invalid, or generated invoice content cannot fit the printable page.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The data operator MUST be able to process every supported source file in the designated Bassit data collection, and the system MUST report each file as processed, partially processed, or failed.
- **FR-002**: The system MUST retain enough source provenance to identify which file and source record contributed to each imported billing record.
- **FR-003**: The system MUST identify duplicate business records across files and maintain one canonical production record for each business identity.
- **FR-004**: When duplicate records conflict, the system MUST select values from the newest record with trustworthy chronology; it MUST report records whose chronology or identity cannot be resolved and MUST NOT silently choose a winner for them.
- **FR-005**: Reprocessing an unchanged file or file set MUST NOT create duplicate business records or change canonical values without a newer valid source record.
- **FR-006**: The system MUST prevent records with missing or invalid required relationships from entering the production billing dataset and MUST report them for review.
- **FR-007**: The web application MUST maintain its own user access and application configuration information separately from imported Bassit billing and invoice data.
- **FR-008**: The web application MUST require users to sign in and MUST restrict viewing, editing, and template management according to the user's granted access.
- **FR-009**: An authorized user MUST be able to find and view client, billing, and invoice information.
- **FR-010**: An authorized user MUST be able to edit supported billing and invoice fields, review changes, and explicitly submit them before they are saved.
- **FR-011**: The application MUST validate submitted data, explain rejected changes, preserve entered values where possible after a failure, and clearly distinguish saved changes from unsaved changes.
- **FR-012**: The application MUST avoid a full-page reload for routine invoice and billing data entry, save, and navigation interactions, while keeping the user's current context and unsaved values clear.
- **FR-013**: An authorized user MUST be able to create, edit, and manage invoice templates, add a logo, arrange invoice content, and map displayed fields to available client and invoice data.
- **FR-014**: The application MUST identify missing or invalid template mappings before producing an invoice that could misrepresent billing data.
- **FR-015**: An authorized user MUST be able to select an invoice and valid template and produce a printable PDF containing the saved invoice data and selected template presentation.
- **FR-016**: The system MUST preserve a reviewable history of imported record provenance and user-submitted billing and invoice changes.

### Key Entities *(include if feature involves data)*

- **Source File**: A legacy data file with an identity, processing status, and source chronology where available.
- **Import Record**: A record extracted from a source file, including its legacy identity, source provenance, values, and chronology or conflict status.
- **Client**: A customer or organization associated with billing records and invoices.
- **Billing Record**: A set of customer billing details that may be referenced by an invoice.
- **Invoice**: A customer-facing billing document with identity, dates, status, amounts, and related billing details.
- **Application User**: A person who signs in and has access rights and application-specific settings.
- **Invoice Template**: A user-managed arrangement of invoice content, logo, and mapped data fields.
- **Template Field Mapping**: A link between a displayed template field and an available client or invoice value.
- **Generated Invoice**: A printable representation of an invoice using its saved data and a selected template.
- **Change History**: A reviewable record of source provenance and user-submitted changes to billing and invoice data.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of discovered source files receive a recorded processing outcome, and every extracted record is either included in canonical data or explicitly available for review; no source records are silently dropped.
- **SC-002**: Processing an identical file set twice produces no additional duplicate business records and leaves canonical values unchanged.
- **SC-003**: 100% of records in the production billing dataset satisfy required relationships; unresolved chronology, identity, and relationship conflicts are visible for review.
- **SC-004**: At least 90% of representative users can find an invoice, update a valid field, submit the change, and confirm the saved value without assistance in under 3 minutes.
- **SC-005**: At least 95% of valid invoice submissions show a clear saved or actionable error result within 2 seconds under normal operating conditions.
- **SC-006**: At least 90% of representative users can create a template with a logo and field mappings and produce a printable invoice PDF in under 10 minutes without assistance.
- **SC-007**: 100% of generated PDFs for invoices with complete data and valid templates contain the saved values for all mapped fields and are usable for printing without manual re-entry.

## Assumptions

- The supported Bassit file formats, record identities, and source chronology will be identified during the data-analysis phase before production loading.
- A trustworthy record-update timestamp takes precedence over file backup chronology; otherwise, the newest reliably dated backup is used. If neither can distinguish conflicting values, the conflicting records are retained for review rather than guessed.
- Every source record must be traceable to its origin, including records held for review, so operators can resolve import issues without losing source evidence.
- The application has a separate user and configuration boundary from the imported billing data; the exact sign-in provider and deployment arrangement are project decisions for planning.
- Users manage their own invoice templates unless the organization later defines a shared-template permission model.
- The first release covers client billing, invoice data entry and editing, invoice templates, and printable PDFs. Other Bassit modules, payment processing, invoice delivery, and accounting-ledger functionality are outside this feature.
- Users have permission to access the existing source files and to review records held for import resolution.