-- M4: confirmation-gated ticket drafts for the conversational agent.
-- All writes are performed inside narrow SECURITY DEFINER functions. The
-- app_api role cannot directly mutate pending_actions; identity is taken only
-- from transaction-local app.uid()/app.org_id() set by TenantConnectionPool.

CREATE OR REPLACE FUNCTION app.create_pending_ticket(
  p_conversation_id uuid,
  p_payload jsonb
)
RETURNS TABLE (action_id uuid, expires_at timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $m4$
DECLARE
  actor uuid := app.uid();
  organization uuid := app.org_id();
  action uuid;
  expiry timestamptz;
  title_value text;
  description_value text;
  priority_value text;
BEGIN
  IF actor IS NULL OR organization IS NULL OR NOT app.is_member(actor) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  IF p_conversation_id IS NULL OR p_payload IS NULL
     OR pg_catalog.jsonb_typeof(p_payload) <> 'object'
     OR (p_payload - ARRAY['title', 'description', 'priority']::text[]) <> '{}'::jsonb
     OR NOT (p_payload ? 'title') OR NOT (p_payload ? 'description') THEN
    RAISE EXCEPTION 'Invalid ticket draft payload' USING ERRCODE = '22023';
  END IF;

  title_value := p_payload->>'title';
  description_value := p_payload->>'description';
  priority_value := COALESCE(p_payload->>'priority', 'medium');
  IF title_value IS NULL OR pg_catalog.char_length(pg_catalog.btrim(title_value)) NOT BETWEEN 1 AND 200
     OR description_value IS NULL OR pg_catalog.char_length(pg_catalog.btrim(description_value)) NOT BETWEEN 1 AND 20000
     OR priority_value NOT IN ('low', 'medium', 'high') THEN
    RAISE EXCEPTION 'Invalid ticket draft fields' USING ERRCODE = '22023';
  END IF;

  PERFORM 1
    FROM public.conversations AS c
   WHERE c.org_id = organization
     AND c.id = p_conversation_id
     AND c.user_id = actor
     AND c.deleted_at IS NULL
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Conversation not found' USING ERRCODE = 'P0002';
  END IF;

  expiry := pg_catalog.now() + interval '15 minutes';
  INSERT INTO public.pending_actions
    (org_id, user_id, conversation_id, type, payload, expires_at)
  VALUES
    (organization, actor, p_conversation_id, 'draft_ticket',
     pg_catalog.jsonb_build_object(
       'title', pg_catalog.btrim(title_value),
       'description', pg_catalog.btrim(description_value),
       'priority', priority_value
     ), expiry)
  RETURNING id INTO action;

  INSERT INTO public.audit_events
    (org_id, actor_id, action, target_type, target_id, outcome)
  VALUES (organization, actor, 'ticket.draft.created', 'pending_action', action::text, 'success');

  RETURN QUERY SELECT action, expiry;
END
$m4$;

CREATE OR REPLACE FUNCTION app.list_open_pending_ticket_actions(
  p_conversation_id uuid
)
RETURNS TABLE (id uuid, expires_at timestamptz)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $m4$
DECLARE
  actor uuid := app.uid();
  organization uuid := app.org_id();
BEGIN
  IF actor IS NULL OR organization IS NULL OR NOT app.is_member(actor) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  IF p_conversation_id IS NULL OR NOT EXISTS (
    SELECT 1 FROM public.conversations c
     WHERE c.org_id = organization AND c.id = p_conversation_id
       AND c.user_id = actor AND c.deleted_at IS NULL
  ) THEN
    RAISE EXCEPTION 'Conversation not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN QUERY
    SELECT p.id, p.expires_at
      FROM public.pending_actions p
     WHERE p.org_id = organization
       AND p.user_id = actor
       AND p.conversation_id = p_conversation_id
       AND p.type = 'draft_ticket'
       AND p.consumed_at IS NULL
       AND p.expires_at > pg_catalog.now()
     ORDER BY p.expires_at DESC
     LIMIT 10;
END
$m4$;

CREATE OR REPLACE FUNCTION app.confirm_pending_ticket(p_action_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $m4$
DECLARE
  actor uuid := app.uid();
  organization uuid := app.org_id();
  pending public.pending_actions%ROWTYPE;
  ticket_row public.tickets%ROWTYPE;
  ticket_number bigint;
  email_address text;
BEGIN
  IF actor IS NULL OR organization IS NULL OR NOT app.is_member(actor) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  IF p_action_id IS NULL THEN
    RAISE EXCEPTION 'Pending action is invalid or expired' USING ERRCODE = '22023';
  END IF;

  -- Row lock makes confirmation single-use under concurrent requests.
  SELECT p.* INTO pending
    FROM public.pending_actions p
   WHERE p.id = p_action_id
     AND p.org_id = organization
     AND p.user_id = actor
     AND p.type = 'draft_ticket'
     AND p.consumed_at IS NULL
     AND p.expires_at > pg_catalog.now()
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Pending action is invalid, expired, or already consumed'
      USING ERRCODE = '22023';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.conversations c
     WHERE c.org_id = organization
       AND c.id = pending.conversation_id
       AND c.user_id = actor
       AND c.deleted_at IS NULL
  ) THEN
    RAISE EXCEPTION 'Pending action is invalid, expired, or already consumed'
      USING ERRCODE = '22023';
  END IF;

  IF pg_catalog.jsonb_typeof(pending.payload) <> 'object'
     OR NOT (pending.payload ? 'title')
     OR NOT (pending.payload ? 'description')
     OR pending.payload->>'priority' NOT IN ('low', 'medium', 'high')
     OR pg_catalog.char_length(pg_catalog.btrim(pending.payload->>'title')) NOT BETWEEN 1 AND 200
     OR pg_catalog.char_length(pg_catalog.btrim(pending.payload->>'description')) NOT BETWEEN 1 AND 20000 THEN
    RAISE EXCEPTION 'Pending ticket draft is invalid' USING ERRCODE = '22023';
  END IF;

  PERFORM app.consume_quota('ticket_user_day', actor, 20, 86400);
  ticket_number := app.next_ticket_number();

  INSERT INTO public.tickets
    (org_id, number, requester_id, title, description, priority)
  VALUES
    (organization, ticket_number, actor,
     pg_catalog.btrim(pending.payload->>'title'),
     pg_catalog.btrim(pending.payload->>'description'),
     pending.payload->>'priority')
  RETURNING * INTO ticket_row;

  UPDATE public.pending_actions
     SET consumed_at = pg_catalog.now()
   WHERE id = pending.id
     AND org_id = organization
     AND user_id = actor
     AND consumed_at IS NULL;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Pending action was already consumed' USING ERRCODE = '22023';
  END IF;

  INSERT INTO public.audit_events
    (org_id, actor_id, action, target_type, target_id, outcome)
  VALUES (organization, actor, 'ticket.created', 'ticket', ticket_row.id::text, 'success');

  email_address := app.email_for_user(actor);
  IF email_address IS NOT NULL AND pg_catalog.btrim(email_address) <> '' THEN
    INSERT INTO public.email_outbox
      (org_id, to_user_id, to_email, template, payload)
    VALUES (
      organization, actor, email_address, 'ticket_created',
      pg_catalog.jsonb_build_object(
        'ticket_number', ticket_row.number,
        'ticket_id', ticket_row.id::text
      )
    );
  END IF;

  RETURN pg_catalog.jsonb_build_object(
    'id', ticket_row.id,
    'number', ticket_row.number,
    'title', ticket_row.title,
    'description', ticket_row.description,
    'priority', ticket_row.priority,
    'status', ticket_row.status,
    'version', ticket_row.version,
    'created_at', ticket_row.created_at,
    'updated_at', ticket_row.updated_at
  );
END
$m4$;

REVOKE ALL ON public.pending_actions FROM app_api;
GRANT SELECT ON public.pending_actions TO app_api;

REVOKE ALL ON FUNCTION app.create_pending_ticket(uuid, jsonb)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.list_open_pending_ticket_actions(uuid)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.confirm_pending_ticket(uuid)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION app.create_pending_ticket(uuid, jsonb) TO app_api;
GRANT EXECUTE ON FUNCTION app.list_open_pending_ticket_actions(uuid) TO app_api;
GRANT EXECUTE ON FUNCTION app.confirm_pending_ticket(uuid) TO app_api;
