-- M2: replace the empty single-user prototype schema with tenant-aware tables.
-- This migration refuses to discard legacy data. Apply only through the forward
-- migration chain; the M1 and bootstrap migrations remain immutable.

DO $$
DECLARE
  legacy_tickets bigint := 0;
  legacy_audit bigint := 0;
BEGIN
  IF to_regclass('public.tickets') IS NOT NULL THEN
    EXECUTE 'SELECT count(*) FROM public.tickets' INTO legacy_tickets;
  END IF;
  IF to_regclass('public.ticket_audit_events') IS NOT NULL THEN
    EXECUTE 'SELECT count(*) FROM public.ticket_audit_events' INTO legacy_audit;
  END IF;
  IF legacy_tickets <> 0 OR legacy_audit <> 0 THEN
    RAISE EXCEPTION
      'M2 refused to replace legacy tables: tickets=%, ticket_audit_events=%; export and migrate this data before proceeding',
      legacy_tickets, legacy_audit
      USING ERRCODE = '55000';
  END IF;
END
$$;

-- These tables were verified empty immediately before migration and are only
-- removed after the guard above succeeds.
DROP TABLE IF EXISTS public.ticket_audit_events;
DROP TABLE IF EXISTS public.tickets;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'app_api') THEN
    CREATE ROLE app_api LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
  ELSE
    -- Never try to demote an unexpected privileged role from a migration
    -- connection that may have CREATEROLE but is not a true superuser.
    IF EXISTS (
      SELECT 1 FROM pg_catalog.pg_roles
      WHERE rolname = 'app_api' AND (rolsuper OR rolbypassrls)
    ) THEN
      RAISE EXCEPTION 'Existing app_api role is privileged; resolve it manually before M2';
    END IF;
    ALTER ROLE app_api LOGIN NOINHERIT;
  END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS app;
REVOKE ALL ON SCHEMA app FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA app TO app_api;
GRANT USAGE ON SCHEMA public TO app_api;

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
GRANT USAGE ON SCHEMA extensions TO app_api;

CREATE TABLE public.organizations (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  name text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 120),
  slug text NOT NULL UNIQUE
    CHECK (slug = lower(slug) AND slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
           AND char_length(slug) BETWEEN 2 AND 63),
  settings jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(settings) = 'object'),
  next_ticket_number bigint NOT NULL DEFAULT 1 CHECK (next_ticket_number > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE TABLE public.profiles (
  user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  display_name text CHECK (display_name IS NULL OR char_length(display_name) <= 120),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE public.memberships (
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  role text NOT NULL CHECK (role IN ('requester', 'agent', 'admin', 'owner')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, user_id)
);

CREATE TABLE public.invitations (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  email text NOT NULL CHECK (char_length(btrim(email)) BETWEEN 3 AND 320),
  role text NOT NULL CHECK (role IN ('requester', 'agent', 'admin')),
  token_hash text NOT NULL UNIQUE
    CHECK (token_hash ~ '^[a-f0-9]{64}$'),
  created_by uuid,
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  FOREIGN KEY (org_id, created_by)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (created_by),
  CHECK (expires_at > created_at),
  CHECK (accepted_at IS NULL OR accepted_at >= created_at)
);

CREATE TABLE public.conversations (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  user_id uuid NOT NULL,
  title text NOT NULL DEFAULT 'New conversation'
    CHECK (char_length(btrim(title)) BETWEEN 1 AND 200),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  UNIQUE (org_id, id),
  FOREIGN KEY (org_id, user_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE CASCADE
);

CREATE TABLE public.messages (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL,
  conversation_id uuid NOT NULL,
  user_id uuid NOT NULL,
  role text NOT NULL CHECK (role IN ('user', 'assistant')),
  content text NOT NULL CHECK (char_length(content) BETWEEN 1 AND 20000),
  citations jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(citations) = 'array'),
  feedback text CHECK (feedback IS NULL OR feedback IN ('positive', 'negative')),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, conversation_id)
    REFERENCES public.conversations(org_id, id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, user_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE CASCADE
);

CREATE TABLE public.pending_actions (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL,
  user_id uuid NOT NULL,
  conversation_id uuid NOT NULL,
  type text NOT NULL CHECK (type IN ('draft_ticket')),
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
  expires_at timestamptz NOT NULL,
  consumed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, user_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, conversation_id)
    REFERENCES public.conversations(org_id, id) ON DELETE CASCADE,
  CHECK (expires_at > created_at),
  CHECK (consumed_at IS NULL OR consumed_at >= created_at)
);

CREATE TABLE public.tickets (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  number bigint NOT NULL CHECK (number > 0),
  requester_id uuid NOT NULL,
  assignee_id uuid,
  title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 200),
  description text NOT NULL CHECK (char_length(btrim(description)) BETWEEN 1 AND 20000),
  priority text NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
  status text NOT NULL DEFAULT 'open'
    CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
  version integer NOT NULL DEFAULT 1 CHECK (version > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  resolved_at timestamptz,
  closed_at timestamptz,
  UNIQUE (org_id, id),
  UNIQUE (org_id, number),
  FOREIGN KEY (org_id, requester_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE RESTRICT,
  FOREIGN KEY (org_id, assignee_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (assignee_id),
  CHECK (resolved_at IS NULL OR resolved_at >= created_at),
  CHECK (closed_at IS NULL OR closed_at >= created_at)
);

CREATE TABLE public.ticket_comments (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL,
  ticket_id uuid NOT NULL,
  author_id uuid,
  body text NOT NULL CHECK (char_length(btrim(body)) BETWEEN 1 AND 10000),
  internal boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, ticket_id)
    REFERENCES public.tickets(org_id, id) ON DELETE CASCADE,
  FOREIGN KEY (org_id, author_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (author_id)
);

CREATE TABLE public.kb_documents (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 240),
  owner_id uuid,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'archived')),
  current_version integer NOT NULL DEFAULT 1 CHECK (current_version > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  FOREIGN KEY (org_id, owner_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (owner_id)
);

CREATE TABLE public.kb_chunks (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL,
  document_id uuid NOT NULL,
  version integer NOT NULL CHECK (version > 0),
  ordinal integer NOT NULL CHECK (ordinal >= 0),
  content text NOT NULL CHECK (char_length(content) BETWEEN 1 AND 12000),
  embedding extensions.vector(384),
  tsv tsvector NOT NULL DEFAULT ''::tsvector,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, document_id)
    REFERENCES public.kb_documents(org_id, id) ON DELETE CASCADE,
  UNIQUE (org_id, document_id, version, ordinal)
);

CREATE TABLE public.idempotency_keys (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL,
  user_id uuid NOT NULL,
  key text NOT NULL CHECK (char_length(btrim(key)) BETWEEN 1 AND 200),
  request_hash text NOT NULL CHECK (request_hash ~ '^[a-f0-9]{64}$'),
  response jsonb NOT NULL DEFAULT '{}'::jsonb,
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, user_id, key),
  FOREIGN KEY (org_id, user_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE CASCADE,
  CHECK (expires_at > created_at)
);

CREATE TABLE public.audit_events (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  actor_id uuid,
  action text NOT NULL CHECK (char_length(btrim(action)) BETWEEN 1 AND 120),
  target_type text NOT NULL CHECK (char_length(btrim(target_type)) BETWEEN 1 AND 80),
  target_id text,
  outcome text NOT NULL DEFAULT 'success' CHECK (outcome IN ('success', 'denied', 'failure')),
  request_id text CHECK (request_id IS NULL OR char_length(request_id) <= 160),
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(metadata) = 'object'),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, actor_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (actor_id)
);

CREATE TABLE public.usage_daily (
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  user_id uuid NOT NULL,
  day date NOT NULL,
  requests bigint NOT NULL DEFAULT 0 CHECK (requests >= 0),
  input_tokens bigint NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
  output_tokens bigint NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, user_id, day),
  FOREIGN KEY (org_id, user_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE CASCADE
);

CREATE TABLE public.email_outbox (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  to_user_id uuid,
  to_email text NOT NULL CHECK (char_length(btrim(to_email)) BETWEEN 3 AND 320),
  template text NOT NULL CHECK (char_length(btrim(template)) BETWEEN 1 AND 120),
  payload jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(payload) = 'object'),
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  next_attempt_at timestamptz NOT NULL DEFAULT now(),
  sent_at timestamptz,
  FOREIGN KEY (org_id, to_user_id)
    REFERENCES public.memberships(org_id, user_id) ON DELETE SET NULL (to_user_id)
);

CREATE INDEX memberships_user_status_idx
  ON public.memberships (user_id, status, org_id);
CREATE INDEX invitations_org_expiry_idx
  ON public.invitations (org_id, expires_at) WHERE accepted_at IS NULL;
CREATE INDEX conversations_org_user_updated_idx
  ON public.conversations (org_id, user_id, updated_at DESC)
  WHERE deleted_at IS NULL;
CREATE INDEX messages_conversation_created_idx
  ON public.messages (org_id, conversation_id, created_at);
CREATE INDEX pending_actions_user_expiry_idx
  ON public.pending_actions (org_id, user_id, expires_at)
  WHERE consumed_at IS NULL;
CREATE INDEX tickets_org_status_created_idx
  ON public.tickets (org_id, status, created_at DESC);
CREATE INDEX tickets_org_requester_created_idx
  ON public.tickets (org_id, requester_id, created_at DESC);
CREATE INDEX tickets_org_assignee_status_idx
  ON public.tickets (org_id, assignee_id, status, updated_at DESC);
CREATE INDEX ticket_comments_ticket_created_idx
  ON public.ticket_comments (org_id, ticket_id, created_at);
CREATE INDEX kb_documents_org_status_updated_idx
  ON public.kb_documents (org_id, status, updated_at DESC);
CREATE INDEX kb_chunks_document_version_idx
  ON public.kb_chunks (org_id, document_id, version, ordinal);
CREATE INDEX idempotency_keys_expiry_idx
  ON public.idempotency_keys (expires_at);
CREATE INDEX audit_events_org_created_idx
  ON public.audit_events (org_id, created_at DESC);
CREATE INDEX audit_events_org_target_idx
  ON public.audit_events (org_id, target_type, target_id)
  WHERE target_id IS NOT NULL;
CREATE INDEX usage_daily_org_day_idx
  ON public.usage_daily (org_id, day);
CREATE INDEX email_outbox_pending_idx
  ON public.email_outbox (next_attempt_at, created_at)
  WHERE sent_at IS NULL;

-- Transaction-local identity context. The API must set these inside every
-- transaction; custom GUCs are cleared automatically at transaction end.
CREATE FUNCTION app.uid() RETURNS uuid
LANGUAGE sql STABLE
SET search_path = ''
AS $$
  SELECT nullif(pg_catalog.current_setting('app.user_id', true), '')::uuid
$$;

CREATE FUNCTION app.org_id() RETURNS uuid
LANGUAGE sql STABLE
SET search_path = ''
AS $$
  SELECT nullif(pg_catalog.current_setting('app.org_id', true), '')::uuid
$$;

-- Membership lookup is SECURITY DEFINER only to avoid recursive RLS on the
-- memberships table. It returns a role, never membership rows or user data.
CREATE FUNCTION app.role() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT m.role
  FROM public.memberships AS m
  WHERE m.org_id = app.org_id()
    AND m.user_id = app.uid()
    AND m.status = 'active'
  LIMIT 1
$$;

CREATE FUNCTION app.is_member(p_user_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.memberships AS m
    WHERE m.org_id = app.org_id()
      AND m.user_id = p_user_id
      AND m.status = 'active'
  )
$$;

CREATE FUNCTION app.create_organization(p_name text, p_slug text)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  actor uuid := app.uid();
  new_org uuid;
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

  INSERT INTO public.organizations(name, slug)
  VALUES (btrim(p_name), p_slug)
  RETURNING id INTO new_org;

  INSERT INTO public.memberships(org_id, user_id, role, status)
  VALUES (new_org, actor, 'owner', 'active');

  RETURN new_org;
END
$$;

-- The API hashes the one-time invitation token (SHA-256 hex) before calling
-- this function. The function locks the invite row and binds it to the
-- authenticated user's confirmed Supabase Auth email.
CREATE FUNCTION app.accept_invitation(p_token_hash text)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  actor uuid := app.uid();
  actor_email text;
  invite public.invitations%ROWTYPE;
BEGIN
  IF actor IS NULL THEN
    RAISE EXCEPTION 'Authenticated user context is required' USING ERRCODE = '28000';
  END IF;
  IF p_token_hash IS NULL OR p_token_hash !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'Invitation is invalid or expired' USING ERRCODE = '28000';
  END IF;

  SELECT i.* INTO invite
  FROM public.invitations AS i
  WHERE i.token_hash = p_token_hash
    AND i.accepted_at IS NULL
    AND i.expires_at > now()
  FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Invitation is invalid or expired' USING ERRCODE = '28000';
  END IF;

  SELECT lower(u.email) INTO actor_email
  FROM auth.users AS u
  WHERE u.id = actor AND u.email_confirmed_at IS NOT NULL;

  IF actor_email IS NULL OR actor_email <> lower(invite.email) THEN
    RAISE EXCEPTION 'Invitation is invalid or expired' USING ERRCODE = '28000';
  END IF;

  INSERT INTO public.memberships(org_id, user_id, role, status)
  VALUES (invite.org_id, actor, invite.role, 'active');

  UPDATE public.invitations
  SET accepted_at = now()
  WHERE id = invite.id AND accepted_at IS NULL;

  RETURN invite.org_id;
END
$$;

CREATE FUNCTION app.guard_last_active_owner()
RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  losing_owner boolean := false;
  remaining_owners bigint;
BEGIN
  IF OLD.role = 'owner' AND OLD.status = 'active' THEN
    IF TG_OP = 'DELETE' THEN
      losing_owner := true;
    ELSE
      losing_owner := (NEW.role <> 'owner' OR NEW.status <> 'active');
    END IF;
  END IF;

  IF losing_owner THEN
    -- Serialize owner changes within one organization to prevent two concurrent
    -- updates from each observing the other owner and both committing.
    PERFORM 1 FROM public.organizations AS o WHERE o.id = OLD.org_id FOR UPDATE;

    -- A parent organization deletion may cascade through every membership.
    IF FOUND THEN
      SELECT count(*) INTO remaining_owners
      FROM public.memberships AS m
      WHERE m.org_id = OLD.org_id
        AND m.user_id <> OLD.user_id
        AND m.role = 'owner'
        AND m.status = 'active';
      IF remaining_owners = 0 THEN
        RAISE EXCEPTION 'An organization must retain at least one active owner'
          USING ERRCODE = '23514';
      END IF;
    END IF;
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END
$$;

CREATE TRIGGER memberships_preserve_owner
BEFORE UPDATE OF role, status OR DELETE ON public.memberships
FOR EACH ROW EXECUTE FUNCTION app.guard_last_active_owner();

CREATE FUNCTION app.guard_requester_ticket_update()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
  IF app.role() = 'requester' THEN
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.org_id IS DISTINCT FROM OLD.org_id
       OR NEW.number IS DISTINCT FROM OLD.number
       OR NEW.requester_id IS DISTINCT FROM OLD.requester_id
       OR NEW.assignee_id IS DISTINCT FROM OLD.assignee_id
       OR NEW.title IS DISTINCT FROM OLD.title
       OR NEW.description IS DISTINCT FROM OLD.description
       OR NEW.priority IS DISTINCT FROM OLD.priority
       OR NEW.resolved_at IS DISTINCT FROM OLD.resolved_at
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
      RAISE EXCEPTION 'Requesters may only change the status of their own tickets'
        USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END
$$;

CREATE TRIGGER tickets_requester_update_guard
BEFORE UPDATE ON public.tickets
FOR EACH ROW EXECUTE FUNCTION app.guard_requester_ticket_update();

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA app FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION app.uid() TO app_api;
GRANT EXECUTE ON FUNCTION app.org_id() TO app_api;
GRANT EXECUTE ON FUNCTION app.role() TO app_api;
GRANT EXECUTE ON FUNCTION app.is_member(uuid) TO app_api;
GRANT EXECUTE ON FUNCTION app.create_organization(text, text) TO app_api;
GRANT EXECUTE ON FUNCTION app.accept_invitation(text) TO app_api;

-- No browser role gets direct SQL table access. RLS remains a second barrier
-- for every app_api query, including reads made through pooled connections.
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
GRANT SELECT, UPDATE ON public.organizations TO app_api;
GRANT SELECT, INSERT, UPDATE ON public.profiles TO app_api;
GRANT SELECT, UPDATE, DELETE ON public.memberships TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.invitations TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.conversations TO app_api;
GRANT SELECT, INSERT, UPDATE ON public.messages TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.pending_actions TO app_api;
GRANT SELECT, INSERT, UPDATE ON public.tickets TO app_api;
GRANT SELECT, INSERT ON public.ticket_comments TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.kb_documents TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.kb_chunks TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.idempotency_keys TO app_api;
GRANT SELECT, INSERT ON public.audit_events TO app_api;
GRANT SELECT, INSERT, UPDATE ON public.usage_daily TO app_api;
GRANT INSERT ON public.email_outbox TO app_api;

ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organizations FORCE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles FORCE ROW LEVEL SECURITY;
ALTER TABLE public.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.memberships FORCE ROW LEVEL SECURITY;
ALTER TABLE public.invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invitations FORCE ROW LEVEL SECURITY;
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversations FORCE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages FORCE ROW LEVEL SECURITY;
ALTER TABLE public.pending_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pending_actions FORCE ROW LEVEL SECURITY;
ALTER TABLE public.tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tickets FORCE ROW LEVEL SECURITY;
ALTER TABLE public.ticket_comments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ticket_comments FORCE ROW LEVEL SECURITY;
ALTER TABLE public.kb_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.kb_documents FORCE ROW LEVEL SECURITY;
ALTER TABLE public.kb_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.kb_chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE public.idempotency_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.idempotency_keys FORCE ROW LEVEL SECURITY;
ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;
ALTER TABLE public.usage_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_daily FORCE ROW LEVEL SECURITY;
ALTER TABLE public.email_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_outbox FORCE ROW LEVEL SECURITY;

CREATE POLICY organizations_read ON public.organizations
FOR SELECT TO app_api
USING (id = app.org_id() AND app.role() IS NOT NULL);
CREATE POLICY organizations_update ON public.organizations
FOR UPDATE TO app_api
USING (id = app.org_id() AND app.role() IN ('admin', 'owner'))
WITH CHECK (id = app.org_id() AND app.role() IN ('admin', 'owner'));

CREATE POLICY profiles_read ON public.profiles
FOR SELECT TO app_api USING (user_id = app.uid());
CREATE POLICY profiles_insert ON public.profiles
FOR INSERT TO app_api WITH CHECK (user_id = app.uid());
CREATE POLICY profiles_update ON public.profiles
FOR UPDATE TO app_api USING (user_id = app.uid())
WITH CHECK (user_id = app.uid());

CREATE POLICY memberships_read ON public.memberships
FOR SELECT TO app_api
USING (org_id = app.org_id()
  AND (user_id = app.uid() OR app.role() IN ('admin', 'owner')));
CREATE POLICY memberships_update ON public.memberships
FOR UPDATE TO app_api
USING (org_id = app.org_id()
  AND app.role() IN ('admin', 'owner')
  AND (role <> 'owner' OR app.role() = 'owner'))
WITH CHECK (org_id = app.org_id()
  AND app.role() IN ('admin', 'owner')
  AND (role <> 'owner' OR app.role() = 'owner'));
CREATE POLICY memberships_delete ON public.memberships
FOR DELETE TO app_api
USING (org_id = app.org_id()
  AND app.role() IN ('admin', 'owner')
  AND (role <> 'owner' OR app.role() = 'owner'));

CREATE POLICY invitations_read ON public.invitations
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));
CREATE POLICY invitations_insert ON public.invitations
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));
CREATE POLICY invitations_update ON public.invitations
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'))
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));
CREATE POLICY invitations_delete ON public.invitations
FOR DELETE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));

CREATE POLICY conversations_read ON public.conversations
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (user_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner')));
CREATE POLICY conversations_insert ON public.conversations
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY conversations_update ON public.conversations
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL)
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY conversations_delete ON public.conversations
FOR DELETE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);

CREATE POLICY messages_read ON public.messages
FOR SELECT TO app_api
USING (org_id = app.org_id() AND EXISTS (
  SELECT 1 FROM public.conversations c
  WHERE c.org_id = messages.org_id
    AND c.id = messages.conversation_id
    AND (c.user_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner'))
));
CREATE POLICY messages_insert ON public.messages
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND user_id = app.uid()
  AND app.role() IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM public.conversations c
    WHERE c.org_id = messages.org_id
      AND c.id = messages.conversation_id
      AND (c.user_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner'))
  ));
CREATE POLICY messages_update ON public.messages
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL)
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);

CREATE POLICY pending_actions_read ON public.pending_actions
FOR SELECT TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY pending_actions_insert ON public.pending_actions
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM public.conversations c
    WHERE c.org_id = pending_actions.org_id
      AND c.id = pending_actions.conversation_id
      AND c.user_id = app.uid()
  ));
CREATE POLICY pending_actions_update ON public.pending_actions
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL)
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY pending_actions_delete ON public.pending_actions
FOR DELETE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);

CREATE POLICY tickets_read ON public.tickets
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (requester_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner')));
CREATE POLICY tickets_insert ON public.tickets
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND requester_id = app.uid()
  AND assignee_id IS NULL AND app.role() IS NOT NULL);
CREATE POLICY tickets_update ON public.tickets
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (requester_id = app.uid() OR app.role() IN ('agent', 'admin', 'owner')))
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (app.role() IN ('agent', 'admin', 'owner')
    OR (requester_id = app.uid() AND assignee_id IS NULL
      AND status IN ('open', 'closed'))));

CREATE POLICY ticket_comments_read ON public.ticket_comments
FOR SELECT TO app_api
USING (org_id = app.org_id() AND EXISTS (
  SELECT 1 FROM public.tickets t
  WHERE t.org_id = ticket_comments.org_id
    AND t.id = ticket_comments.ticket_id
    AND (app.role() IN ('agent', 'admin', 'owner')
      OR (t.requester_id = app.uid() AND internal = false))
));
CREATE POLICY ticket_comments_insert ON public.ticket_comments
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND author_id = app.uid()
  AND EXISTS (
    SELECT 1 FROM public.tickets t
    WHERE t.org_id = ticket_comments.org_id
      AND t.id = ticket_comments.ticket_id
      AND (app.role() IN ('agent', 'admin', 'owner')
        OR (t.requester_id = app.uid() AND internal = false))
  ));

CREATE POLICY kb_documents_read ON public.kb_documents
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (status = 'published' OR app.role() IN ('admin', 'owner')));
CREATE POLICY kb_documents_insert ON public.kb_documents
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));
CREATE POLICY kb_documents_update ON public.kb_documents
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'))
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));
CREATE POLICY kb_documents_delete ON public.kb_documents
FOR DELETE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));

CREATE POLICY kb_chunks_read ON public.kb_chunks
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM public.kb_documents d
    WHERE d.org_id = kb_chunks.org_id
      AND d.id = kb_chunks.document_id
      AND (d.status = 'published' OR app.role() IN ('admin', 'owner'))
  ));
CREATE POLICY kb_chunks_insert ON public.kb_chunks
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner')
  AND EXISTS (
    SELECT 1 FROM public.kb_documents d
    WHERE d.org_id = kb_chunks.org_id AND d.id = kb_chunks.document_id
  ));
CREATE POLICY kb_chunks_update ON public.kb_chunks
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'))
WITH CHECK (org_id = app.org_id() AND app.role() IN ('admin', 'owner')
  AND EXISTS (
    SELECT 1 FROM public.kb_documents d
    WHERE d.org_id = kb_chunks.org_id AND d.id = kb_chunks.document_id
  ));
CREATE POLICY kb_chunks_delete ON public.kb_chunks
FOR DELETE TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));

CREATE POLICY idempotency_keys_read ON public.idempotency_keys
FOR SELECT TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY idempotency_keys_insert ON public.idempotency_keys
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY idempotency_keys_update ON public.idempotency_keys
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL)
WITH CHECK (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);
CREATE POLICY idempotency_keys_delete ON public.idempotency_keys
FOR DELETE TO app_api
USING (org_id = app.org_id() AND user_id = app.uid() AND app.role() IS NOT NULL);

CREATE POLICY audit_events_read ON public.audit_events
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IN ('admin', 'owner'));
CREATE POLICY audit_events_insert ON public.audit_events
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (actor_id IS NULL OR actor_id = app.uid()));

CREATE POLICY usage_daily_read ON public.usage_daily
FOR SELECT TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (user_id = app.uid() OR app.role() IN ('admin', 'owner')));
CREATE POLICY usage_daily_insert ON public.usage_daily
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (user_id = app.uid() OR app.role() IN ('admin', 'owner')));
CREATE POLICY usage_daily_update ON public.usage_daily
FOR UPDATE TO app_api
USING (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (user_id = app.uid() OR app.role() IN ('admin', 'owner')))
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (user_id = app.uid() OR app.role() IN ('admin', 'owner')));

CREATE POLICY email_outbox_insert ON public.email_outbox
FOR INSERT TO app_api
WITH CHECK (org_id = app.org_id() AND app.role() IS NOT NULL
  AND (to_user_id IS NULL OR app.is_member(to_user_id)));
