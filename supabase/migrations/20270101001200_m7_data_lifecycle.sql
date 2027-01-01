-- M7: operations, retention, authorized export, and delayed data-lifecycle requests.
-- Forward-only. This migration is intended for disposable/local and CI databases first.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'app_worker') THEN
    CREATE ROLE app_worker LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
  ELSIF EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'app_worker' AND (rolsuper OR rolbypassrls)) THEN
    RAISE EXCEPTION 'Existing app_worker role is privileged; resolve it manually';
  ELSE
    ALTER ROLE app_worker LOGIN NOINHERIT;
  END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS app_worker;
GRANT USAGE ON SCHEMA app, app_worker, public TO app_worker;

-- Preserve ticket history while anonymizing the requester on account deletion.
ALTER TABLE public.tickets ALTER COLUMN requester_id DROP NOT NULL;
ALTER TABLE public.tickets DROP CONSTRAINT IF EXISTS tickets_org_id_requester_id_fkey;
ALTER TABLE public.tickets
  ADD CONSTRAINT tickets_org_id_requester_id_fkey
  FOREIGN KEY (org_id, requester_id)
  REFERENCES public.memberships(org_id, user_id)
  ON DELETE SET NULL (requester_id);

CREATE TABLE public.data_lifecycle_requests (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  kind text NOT NULL CHECK (kind IN ('account_delete', 'organization_delete')),
  org_id uuid,
  requester_id uuid NOT NULL,
  target_user_id uuid,
  confirmation_name text,
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'processing', 'completed', 'cancelled', 'failed')),
  scheduled_for timestamptz NOT NULL,
  completed_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR char_length(last_error_code) <= 80),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (
    (kind = 'account_delete' AND org_id IS NULL
      AND target_user_id = requester_id AND confirmation_name IS NULL)
    OR
    (kind = 'organization_delete' AND org_id IS NOT NULL
      AND target_user_id IS NULL AND confirmation_name IS NOT NULL)
  ),
  CHECK (scheduled_for >= created_at),
  CHECK (completed_at IS NULL OR completed_at >= created_at)
);

CREATE INDEX data_lifecycle_due_idx
  ON public.data_lifecycle_requests (kind, scheduled_for)
  WHERE status IN ('pending', 'failed');
CREATE UNIQUE INDEX data_lifecycle_pending_account_idx
  ON public.data_lifecycle_requests (target_user_id)
  WHERE kind = 'account_delete' AND status IN ('pending', 'processing');
CREATE UNIQUE INDEX data_lifecycle_pending_org_idx
  ON public.data_lifecycle_requests (org_id)
  WHERE kind = 'organization_delete' AND status IN ('pending', 'processing');

REVOKE ALL ON TABLE public.data_lifecycle_requests FROM PUBLIC, anon, authenticated;
ALTER TABLE public.data_lifecycle_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.data_lifecycle_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY data_lifecycle_read ON public.data_lifecycle_requests
FOR SELECT TO app_api
USING (requester_id = app.uid()
  OR (org_id = app.org_id() AND app.role() IN ('admin', 'owner')));
CREATE POLICY data_lifecycle_insert ON public.data_lifecycle_requests
FOR INSERT TO app_api
WITH CHECK (requester_id = app.uid()
  AND ((kind = 'account_delete' AND org_id IS NULL AND target_user_id = app.uid())
    OR (kind = 'organization_delete' AND org_id = app.org_id() AND app.role() = 'owner')));
CREATE POLICY data_lifecycle_cancel ON public.data_lifecycle_requests
FOR UPDATE TO app_api
USING (requester_id = app.uid() AND status = 'pending')
WITH CHECK (requester_id = app.uid() AND status IN ('pending', 'cancelled'));
CREATE POLICY data_lifecycle_worker_read ON public.data_lifecycle_requests
FOR SELECT TO app_worker USING (true);
CREATE POLICY data_lifecycle_worker_update ON public.data_lifecycle_requests
FOR UPDATE TO app_worker USING (true) WITH CHECK (true);
CREATE POLICY memberships_worker_read ON public.memberships
FOR SELECT TO app_worker USING (true);
GRANT SELECT, INSERT, UPDATE ON public.data_lifecycle_requests TO app_api;
GRANT SELECT, UPDATE ON public.data_lifecycle_requests TO app_worker;
GRANT SELECT ON public.memberships TO app_worker;

-- Email payloads can contain raw invitation tokens; they are accessible only to app_worker.
REVOKE ALL ON TABLE public.email_outbox FROM PUBLIC, anon, authenticated;
ALTER TABLE public.email_outbox
  ADD COLUMN last_error_code text CHECK (last_error_code IS NULL OR char_length(last_error_code) <= 80),
  ADD COLUMN failed_at timestamptz;
CREATE INDEX email_outbox_due_idx
  ON public.email_outbox (next_attempt_at, created_at)
  WHERE sent_at IS NULL AND failed_at IS NULL;
CREATE POLICY email_outbox_worker_read ON public.email_outbox
  FOR SELECT TO app_worker USING (true);
CREATE POLICY email_outbox_worker_update ON public.email_outbox
  FOR UPDATE TO app_worker USING (true) WITH CHECK (true);
CREATE POLICY email_outbox_worker_delete ON public.email_outbox
  FOR DELETE TO app_worker USING (true);
GRANT SELECT, UPDATE, DELETE ON public.email_outbox TO app_worker;

CREATE OR REPLACE FUNCTION app_worker.purge_expired_data()
RETURNS TABLE (conversations_deleted bigint, audit_events_deleted bigint, email_outbox_deleted bigint)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $m7$
BEGIN
  DELETE FROM public.conversations
   WHERE updated_at < pg_catalog.now() - interval '90 days';
  GET DIAGNOSTICS conversations_deleted = ROW_COUNT;
  DELETE FROM public.audit_events
   WHERE created_at < pg_catalog.now() - interval '1 year';
  GET DIAGNOSTICS audit_events_deleted = ROW_COUNT;
  DELETE FROM public.email_outbox
   WHERE sent_at < pg_catalog.now() - interval '30 days'
      OR failed_at < pg_catalog.now() - interval '30 days';
  GET DIAGNOSTICS email_outbox_deleted = ROW_COUNT;
  RETURN NEXT;
END
$m7$;

CREATE OR REPLACE FUNCTION app_worker.delete_due_organizations()
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $m7$
DECLARE due record; deleted_count bigint := 0;
BEGIN
  FOR due IN
    SELECT id, org_id
      FROM public.data_lifecycle_requests
     WHERE kind = 'organization_delete'
       AND status IN ('pending', 'failed')
       AND scheduled_for <= pg_catalog.now()
     ORDER BY scheduled_for, id
     LIMIT 50
     FOR UPDATE SKIP LOCKED
  LOOP
    DELETE FROM public.organizations
     WHERE id = due.org_id AND deleted_at IS NOT NULL;
    IF FOUND THEN
      UPDATE public.data_lifecycle_requests
         SET status = 'completed', completed_at = pg_catalog.now(),
             updated_at = pg_catalog.now(), last_error_code = NULL
       WHERE id = due.id;
      deleted_count := deleted_count + 1;
    ELSE
      UPDATE public.data_lifecycle_requests
         SET status = 'failed', completed_at = NULL,
             last_error_code = 'organization_not_marked_deleted',
             updated_at = pg_catalog.now()
       WHERE id = due.id;
    END IF;
  END LOOP;
  RETURN deleted_count;
END
$m7$;

REVOKE ALL ON FUNCTION app_worker.purge_expired_data() FROM PUBLIC, anon, authenticated, app_api;
REVOKE ALL ON FUNCTION app_worker.delete_due_organizations() FROM PUBLIC, anon, authenticated, app_api;
GRANT EXECUTE ON FUNCTION app_worker.purge_expired_data() TO app_worker;
GRANT EXECUTE ON FUNCTION app_worker.delete_due_organizations() TO app_worker;

COMMENT ON TABLE public.data_lifecycle_requests IS
  'M7 delayed account/organization deletion requests; target IDs intentionally have no FK so completion evidence survives deletion.';
COMMENT ON FUNCTION app_worker.purge_expired_data() IS
  'Deletes conversations inactive for 90 days and audit events older than one year.';

-- Acceptance workflows assign unique local PostgreSQL host ports to avoid cross-job collisions.

-- CI runs use per-workflow project IDs and database ports to prevent Docker namespace collisions.
