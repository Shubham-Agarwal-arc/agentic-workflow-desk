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
  CHECK (status <> 'published' OR published_at IS NOT NULL)
);

CREATE INDEX kb_document_versions_lookup_idx
  ON public.kb_document_versions (org_id, document_id, version DESC);
CREATE INDEX kb_document_versions_status_idx
  ON public.kb_document_versions (org_id, status, created_at DESC);

-- Version identity and source metadata are immutable. The only allowed
-- transition is draft -> published, with a one-time published_at timestamp.
CREATE FUNCTION app.guard_kb_document_version()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $m5$
BEGIN
  IF NEW.org_id IS DISTINCT FROM OLD.org_id
     OR NEW.document_id IS DISTINCT FROM OLD.document_id
     OR NEW.version IS DISTINCT FROM OLD.version
     OR NEW.title IS DISTINCT FROM OLD.title
     OR NEW.checksum IS DISTINCT FROM OLD.checksum
     OR NEW.created_by IS DISTINCT FROM OLD.created_by
     OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'Knowledge document versions are immutable'
      USING ERRCODE = '42501';
  END IF;
  IF NEW.status IS DISTINCT FROM OLD.status
     AND NOT (OLD.status = 'draft' AND NEW.status = 'published') THEN
    RAISE EXCEPTION 'Invalid knowledge version state transition'
      USING ERRCODE = '42501';
  END IF;
  IF OLD.published_at IS NOT NULL AND NEW.published_at IS DISTINCT FROM OLD.published_at THEN
    RAISE EXCEPTION 'Published timestamp is immutable'
      USING ERRCODE = '42501';
  END IF;
  IF NEW.status = 'published' AND NEW.published_at IS NULL THEN
    RAISE EXCEPTION 'Published versions require published_at'
      USING ERRCODE = '23514';
  END IF;
  IF NEW.status = 'draft' AND NEW.published_at IS NOT NULL THEN
    RAISE EXCEPTION 'Draft versions cannot have published_at'
      USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END
$m5$;

CREATE TRIGGER kb_document_versions_immutable
BEFORE UPDATE ON public.kb_document_versions
FOR EACH ROW EXECUTE FUNCTION app.guard_kb_document_version();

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

-- Requesters may read only the active published version of a published
-- document. Admins/owners retain access to drafts and historical versions.
DROP POLICY kb_chunks_read ON public.kb_chunks;
CREATE POLICY kb_chunks_read ON public.kb_chunks
FOR SELECT TO app_api
USING (
  org_id = app.org_id()
  AND app.role() IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM public.kb_documents d
    WHERE d.org_id = kb_chunks.org_id
      AND d.id = kb_chunks.document_id
      AND (
        (d.status = 'published' AND kb_chunks.version = d.current_version)
        OR app.role() IN ('admin', 'owner')
      )
  )
);

CREATE POLICY kb_document_versions_read ON public.kb_document_versions
FOR SELECT TO app_api
USING (
  org_id = app.org_id()
  AND app.role() IS NOT NULL
  AND (
    (
      status = 'published'
      AND EXISTS (
        SELECT 1 FROM public.kb_documents d
        WHERE d.org_id = kb_document_versions.org_id
          AND d.id = kb_document_versions.document_id
          AND d.status = 'published'
          AND d.current_version = kb_document_versions.version
      )
    )
    OR app.role() IN ('admin', 'owner')
  )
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
