-- M3 service primitives: ticket numbering, scoped identity lookups, and
-- atomic persistent quota buckets. This migration is forward-only.
CREATE TABLE public.quota_counters (
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  scope text NOT NULL CHECK (scope IN (
    'user_minute', 'user_day', 'org_day', 'ticket_user_day',
    'invitation_org_day', 'workspace_user_total'
  )),
  subject_id uuid NOT NULL,
  window_start timestamptz NOT NULL,
  requests bigint NOT NULL DEFAULT 0 CHECK (requests >= 0),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, scope, subject_id, window_start)
);

CREATE INDEX quota_counters_window_idx
  ON public.quota_counters (scope, window_start);

ALTER TABLE public.quota_counters ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.quota_counters FORCE ROW LEVEL SECURITY;
REVOKE ALL ON public.quota_counters FROM PUBLIC, anon, authenticated, app_api;

CREATE POLICY quota_counters_read ON public.quota_counters
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL);
CREATE POLICY quota_counters_insert ON public.quota_counters
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL);
CREATE POLICY quota_counters_update ON public.quota_counters
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL)
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL);

CREATE OR REPLACE FUNCTION app.next_ticket_number()
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  actor uuid := app.uid();
  organization uuid := app.org_id();
  allocated bigint;
BEGIN
  IF actor IS NULL OR organization IS NULL OR NOT app.is_member(actor) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  UPDATE public.organizations
     SET next_ticket_number = next_ticket_number + 1, updated_at = now()
   WHERE id = organization AND deleted_at IS NULL
   RETURNING next_ticket_number - 1 INTO allocated;
  IF allocated IS NULL THEN
    RAISE EXCEPTION 'Organization not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN allocated;
END
$$;

CREATE OR REPLACE FUNCTION app.email_for_user(p_user_id uuid)
RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT u.email
    FROM auth.users AS u
   WHERE u.id = p_user_id
     AND app.org_id() IS NOT NULL
     AND app.is_member(p_user_id)
     AND (p_user_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner'))
   LIMIT 1
$$;

CREATE OR REPLACE FUNCTION app.list_my_memberships()
RETURNS TABLE (
  org_id uuid,
  organization_name text,
  slug text,
  role text,
  status text
)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT m.org_id, o.name, o.slug, m.role, m.status
    FROM public.memberships AS m
    JOIN public.organizations AS o ON o.id = m.org_id
   WHERE m.user_id = app.uid()
     AND o.deleted_at IS NULL
   ORDER BY o.name, m.org_id
$$;

CREATE OR REPLACE FUNCTION app.consume_quota(
  p_scope text,
  p_subject_id uuid,
  p_limit integer,
  p_window_seconds integer
)
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  actor uuid := app.uid();
  organization uuid := app.org_id();
  bucket timestamptz;
  new_count bigint;
BEGIN
  IF actor IS NULL OR organization IS NULL OR NOT app.is_member(actor) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  IF p_scope NOT IN ('user_minute', 'user_day', 'org_day',
                     'ticket_user_day', 'invitation_org_day')
     OR p_limit < 1 OR p_limit > 100000
     OR p_window_seconds NOT IN (60, 86400) THEN
    RAISE EXCEPTION 'Invalid quota configuration' USING ERRCODE = '22023';
  END IF;
  IF (p_scope IN ('user_minute', 'user_day', 'ticket_user_day')
      AND p_subject_id <> actor)
     OR (p_scope IN ('org_day', 'invitation_org_day')
      AND p_subject_id <> organization) THEN
    RAISE EXCEPTION 'Invalid quota subject' USING ERRCODE = '42501';
  END IF;
  bucket := to_timestamp(
    floor(extract(epoch FROM now()) / p_window_seconds) * p_window_seconds
  );
  INSERT INTO public.quota_counters(org_id, scope, subject_id, window_start, requests)
  VALUES (organization, p_scope, p_subject_id, bucket, 1)
  ON CONFLICT (org_id, scope, subject_id, window_start)
  DO UPDATE SET requests = public.quota_counters.requests + 1,
                updated_at = now()
    WHERE public.quota_counters.requests < p_limit
  RETURNING requests INTO new_count;
  IF new_count IS NULL THEN
    RAISE EXCEPTION 'Quota exceeded' USING ERRCODE = '54000';
  END IF;
  RETURN new_count;
END
$$;

-- Requesters may reopen their own resolved ticket within the 14-day window;
-- the service enforces the time and state-machine rules. RLS allows only the
-- status-only update shape already enforced by the M2 trigger.
DROP POLICY tickets_update ON public.tickets;
CREATE POLICY tickets_update ON public.tickets
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (requester_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner')))
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (app.role() IN ('agent', 'admin', 'owner')
    OR (requester_id = app.uid() AND assignee_id IS NULL
      AND status IN ('open', 'closed', 'in_progress'))));

REVOKE ALL ON FUNCTION app.next_ticket_number() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.email_for_user(uuid) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.list_my_memberships() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.consume_quota(text, uuid, integer, integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION app.next_ticket_number() TO app_api;
GRANT EXECUTE ON FUNCTION app.email_for_user(uuid) TO app_api;
GRANT EXECUTE ON FUNCTION app.list_my_memberships() TO app_api;
GRANT EXECUTE ON FUNCTION app.consume_quota(text, uuid, integer, integer) TO app_api;
