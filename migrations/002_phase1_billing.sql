CREATE TABLE IF NOT EXISTS dbo.canonical_client (
    canonical_id uuid PRIMARY KEY,
    legacy_aliases text[] NOT NULL DEFAULT ARRAY[]::text[],
    payload jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(payload) = 'object')
);

CREATE TABLE IF NOT EXISTS dbo.billing_reference (
    canonical_id uuid PRIMARY KEY,
    legacy_aliases text[] NOT NULL DEFAULT ARRAY[]::text[],
    payload jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(payload) = 'object')
);

CREATE TABLE IF NOT EXISTS dbo.invoice (
    invoice_id uuid PRIMARY KEY,
    legacy_aliases text[] NOT NULL DEFAULT ARRAY[]::text[],
    client_id uuid NOT NULL REFERENCES dbo.canonical_client(canonical_id),
    payload jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(payload) = 'object')
);

CREATE TABLE IF NOT EXISTS dbo.invoice_line (
    invoice_line_id uuid PRIMARY KEY,
    invoice_id uuid NOT NULL REFERENCES dbo.invoice(invoice_id),
    payload jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(payload) = 'object')
);

CREATE TABLE IF NOT EXISTS dbo.canonical_source_link (
    canonical_entity_type text NOT NULL CHECK (
        canonical_entity_type IN (
            'canonical_client', 'billing_reference', 'invoice', 'invoice_line'
        )
    ),
    canonical_id uuid NOT NULL,
    source_row_version_id uuid NOT NULL
        REFERENCES dbo.source_row_version(source_row_version_id),
    selection_reason text NOT NULL CHECK (
        selection_reason IN (
            'newest_trusted_record_date', 'newest_trusted_backup_date',
            'reviewed_resolution'
        )
    ),
    PRIMARY KEY (canonical_entity_type, canonical_id, source_row_version_id)
);

CREATE INDEX IF NOT EXISTS invoice_client_idx ON dbo.invoice (client_id);
CREATE INDEX IF NOT EXISTS invoice_line_invoice_idx ON dbo.invoice_line (invoice_id);
CREATE INDEX IF NOT EXISTS canonical_source_link_row_idx
    ON dbo.canonical_source_link (source_row_version_id);