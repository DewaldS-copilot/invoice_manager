ALTER TABLE dbo.source_table_mapping
    ADD COLUMN IF NOT EXISTS source_field_schema jsonb NOT NULL DEFAULT '[]'::jsonb;