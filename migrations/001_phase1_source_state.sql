CREATE TABLE IF NOT EXISTS dbo.import_migration (
    migration_id text PRIMARY KEY,
    checksum char(64) NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
    applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dbo.import_run (
    run_id uuid PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at timestamptz,
    mode text NOT NULL CHECK (mode IN ('dry_run', 'apply')),
    source_root text NOT NULL,
    status text NOT NULL CHECK (
        status IN ('running', 'completed', 'completed_with_review', 'failed')
    ),
    file_count integer NOT NULL DEFAULT 0 CHECK (file_count >= 0),
    row_count bigint NOT NULL DEFAULT 0 CHECK (row_count >= 0),
    promoted_count bigint NOT NULL DEFAULT 0 CHECK (promoted_count >= 0),
    review_count bigint NOT NULL DEFAULT 0 CHECK (review_count >= 0),
    error_count bigint NOT NULL DEFAULT 0 CHECK (error_count >= 0)
);

CREATE TABLE IF NOT EXISTS dbo.source_file (
    source_file_id uuid PRIMARY KEY,
    relative_path text NOT NULL,
    content_hash char(64) NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    byte_size bigint NOT NULL CHECK (byte_size >= 0),
    extension text NOT NULL,
    detected_type text NOT NULL,
    table_family text,
    filesystem_modified_at timestamptz,
    outcome text NOT NULL CHECK (
        outcome IN (
            'staged', 'unchanged', 'partial', 'review', 'excluded_companion',
            'archived_document', 'unsupported', 'failed'
        )
    ),
    UNIQUE (relative_path, content_hash)
);

CREATE TABLE IF NOT EXISTS dbo.import_run_source_file (
    run_id uuid NOT NULL REFERENCES dbo.import_run(run_id) ON DELETE CASCADE,
    source_file_id uuid NOT NULL REFERENCES dbo.source_file(source_file_id),
    outcome text NOT NULL CHECK (
        outcome IN (
            'staged', 'unchanged', 'partial', 'review', 'excluded_companion',
            'archived_document', 'unsupported', 'failed'
        )
    ),
    PRIMARY KEY (run_id, source_file_id)
);

CREATE TABLE IF NOT EXISTS dbo.source_row_version (
    source_row_version_id uuid PRIMARY KEY,
    source_file_id uuid NOT NULL REFERENCES dbo.source_file(source_file_id),
    table_name text NOT NULL,
    row_locator text NOT NULL,
    legacy_key text,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    record_updated_at timestamptz,
    backup_chronology timestamptz,
    chronology_status text NOT NULL DEFAULT 'unverified',
    row_fingerprint char(64) NOT NULL CHECK (row_fingerprint ~ '^[0-9a-f]{64}$'),
    UNIQUE (source_file_id, table_name, row_locator)
);

CREATE TABLE IF NOT EXISTS dbo.source_table_mapping (
    source_table text PRIMARY KEY,
    scope text NOT NULL CHECK (
        scope IN ('billing', 'required_reference', 'out_of_scope', 'unresolved')
    ),
    canonical_entity text,
    business_key_fields jsonb NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(business_key_fields) = 'array'),
    relationship_fields jsonb NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(relationship_fields) = 'array'),
    chronology_fields jsonb NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(chronology_fields) = 'array')
);

CREATE TABLE IF NOT EXISTS dbo.import_issue (
    issue_id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES dbo.import_run(run_id) ON DELETE CASCADE,
    source_file_id uuid REFERENCES dbo.source_file(source_file_id),
    source_row_version_id uuid REFERENCES dbo.source_row_version(source_row_version_id),
    category text NOT NULL CHECK (
        category IN (
            'decode_failure', 'schema_mismatch', 'identity_ambiguity',
            'chronology_conflict', 'invalid_value', 'missing_relationship',
            'unsupported_format'
        )
    ),
    status text NOT NULL DEFAULT 'open' CHECK (
        status IN ('open', 'resolved', 'dismissed_with_reason')
    ),
    safe_detail text NOT NULL
);

CREATE INDEX IF NOT EXISTS source_row_version_file_idx
    ON dbo.source_row_version (source_file_id);
CREATE INDEX IF NOT EXISTS import_issue_run_status_idx
    ON dbo.import_issue (run_id, status);