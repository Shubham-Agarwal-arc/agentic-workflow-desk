-- M3: user-scoped idempotency for workspace creation and invitation acceptance.
CREATE TABLE public.user_idempotency_keys (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  key text NOT NULL CHECK (char_length(btrim(key)) BETWEEN 1 AND 200),
  request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
  response jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(response) = 'object'),
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, key),
  CHECK (expires_at > created_at)
);

CREATE INDEX user_idempotency_expiry_idx
  ON public.user_idempotency_keys (expires_at);

ALTER TABLE public.user_idempotency_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_idempotency_keys FORCE ROW LEVEL SECURITY;
CREATE POLICY user_idempotency_read ON public.user_idempotency_keys
FOR SELECT TO app_api USING (user_id = app.uid());
CREATE POLICY user_idempotency_insert ON public.user_idempotency_keys
FOR INSERT TO app_api WITH CHECK (user_id = app.uid());
CREATE POLICY user_idempotency_update ON public.user_idempotency_keys
FOR UPDATE TO app_api USING (user_id = app.uid())
WITH CHECK (user_id = app.uid());
CREATE POLICY user_idempotency_delete ON public.user_idempotency_keys
FOR DELETE TO app_api USING (user_id = app.uid());

GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_idempotency_keys TO app_api;

-- Serialize workspace creation per user so concurrent different idempotency
-- keys cannot bypass the three-workspace ceiling.
CREATE OR REPLACE FUNCTION app.create_organization(p_name text, p_slug text)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  actor uuid := app.uid();
  new_org uuid;
  owned_count bigint;
BEGIN
  IF actor IS NULL THEN
    RAISE EXCEPTION 'Authenticated user context is required' USING ERRCODE = '28000';
  END IF;
  IF p_name IS NULL OR char_length(btrim(p_name)) NOT BETWEEN 1 AND 120 THEN
    RAISE EXCEPTION 'Invalid organization name' USING ERRCODE = '22023';
  END IF;
  IF p_slug IS NULL OR p_slug <> lower(p_slug)
     OR p_slug !~ '^[a-z0-9]+(-[a-z0-9]+)*$'
     OR char_length(p_slug) NOT BETWEEN 2 AND 63 THEN
    RAISE EXCEPTION 'Invalid organization slug' USING ERRCODE = '22023';
  END IF;

  PERFORM pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended(actor::text, 0)
  );
  SELECT count(*) INTO owned_count
    FROM public.memberships AS m
   WHERE m.user_id = actor AND m.role = 'owner' AND m.status = 'active';
  IF owned_count >= 3 THEN
    RAISE EXCEPTION 'Workspace creation limit reached' USING ERRCODE = '54000';
  END IF;

  INSERT INTO public.organizations(name, slug)
  VALUES (btrim(p_name), p_slug)
  RETURNING id INTO new_org;

  INSERT INTO public.memberships(org_id, user_id, role, status)
  VALUES (new_org, actor, 'owner', 'active');

  RETURN new_org;
END
$$;
