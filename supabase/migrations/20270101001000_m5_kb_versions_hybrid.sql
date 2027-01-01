-- M5: immutable knowledge document versions and hybrid retrieval indexes.
-- Existing M0-M4 migrations are immutable; this migration only extends the schema.

CREATE TABLE public.kb_document_versions (
  org_id uuid NOT NULL,
  document_id uuid NOT NULL,
  version integer NOT NULL CHECK (version > 0),
  title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 240),
  checksum text NOT NULL CHECK (checksum ~ '^[a-f0-9]{64}$'),
  status text NOT NULL DEFAULT 'draft'
    CHECK (status IN ('draft', 'published', 'archived')),
  created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz,
  PRIMARY KEY (org_id, document_id, version),
  FOREIGN KEY (org_id, document_id)
    REFERENCES public.kb_documents(org_id, id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, created_by)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (created_by),
  CHECK (published_at IS NULL OR published_at >= created_at),
  CHECK ((status = 'published') = (published_at IS NOT NULL))
);

CREATE INDEX kb_document_versions_lookup_idx
  ON public.kb_document_versions (org_id, document_id, version DESC);
CREATE INDEX kb_document_versions_status_idx
  ON public.kb_document_versions (org_id, status, created_at DESC);

-- pgvector and full-text indexes are organization-neutral physically; every
-- query still includes org_id and is additionally constrained by forced RLS.
CREATE INDEX kb_chunks_embedding_hnsw_idx
  ON public.kb_chunks USING hnsw (embedding extensions.vector_cosine_ops)
  WHERE embedding IS NOT NULL;
CREATE INDEX kb_chunks_tsv_gin_idx
  ON public.kb_chunks USING gin (tsv);

ALTER TABLE public.kb_document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.kb_document_versions FORCE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON public.kb_document_versions
  FROM PUBLIC, anon, authenticated, app_api;
GRANT SELECT, INSERT, UPDATE ON public.kb_document_versions TO app_api;

CREATE POLICY kb_document_versions_read ON public.kb_document_versions
FOR SELECT TO app_api
USING (
  org_id = app.org_id()
  AND app.role() IS NOT NULL
  AND (status = 'published' OR app.role() IN ('admin', 'owner'))
);
CREATE POLICY kb_document_versions_insert ON public.kb_document_versions
FOR INSERT TO app_api
WITH CHECK (
  org_id = app.org_id()
  AND app.role() IN ('admin', 'owner')
  AND (created_by IS NULL OR created_by = app.uid())
  AND status = 'draft'
);
CREATE POLICY kb_document_versions_update ON public.kb_document_versions
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'))
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));

COMMENT ON TABLE public.kb_document_versions IS
  'Immutable version metadata for tenant-owned knowledge documents; chunks hold versioned passage content.';
COMMENT ON INDEX public.kb_chunks_embedding_hnsw_idx IS
  'Approximate cosine-nearest-neighbour index; every retrieval query must retain org and published-version predicates.';
