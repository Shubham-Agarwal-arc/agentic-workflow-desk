-- M3: prevent a revoked or accepted invitation from being sent later by
-- the asynchronous email worker.
ALTER TABLE public.email_outbox
  ADD COLUMN cancelled_at timestamptz;

CREATE OR REPLACE FUNCTION app.cancel_invitation_email_on_accept()
RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  IF OLD.accepted_at IS NULL AND NEW.accepted_at IS NOT NULL THEN
    UPDATE public.email_outbox
       SET cancelled_at = now()
     WHERE org_id = NEW.org_id
       AND template = 'invitation'
       AND payload->>'invitation_id' = NEW.id::text
       AND sent_at IS NULL
       AND cancelled_at IS NULL;
  END IF;
  RETURN NEW;
END
$$;

CREATE TRIGGER invitations_cancel_pending_email
AFTER UPDATE OF accepted_at ON public.invitations
FOR EACH ROW
EXECUTE FUNCTION app.cancel_invitation_email_on_accept();

CREATE OR REPLACE FUNCTION app.revoke_invitation(p_invitation_id uuid)
RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  organization uuid := app.org_id();
  actor uuid := app.uid();
BEGIN
  IF actor IS NULL OR organization IS NULL
     OR app.role() NOT IN ('admin', 'owner') THEN
    RAISE EXCEPTION 'Administrator role required' USING ERRCODE = '42501';
  END IF;

  UPDATE public.email_outbox
     SET cancelled_at = now()
   WHERE org_id = organization
     AND template = 'invitation'
     AND payload->>'invitation_id' = p_invitation_id::text
     AND sent_at IS NULL
     AND cancelled_at IS NULL;

  DELETE FROM public.invitations
   WHERE org_id = organization
     AND id = p_invitation_id
     AND accepted_at IS NULL;

  RETURN FOUND;
END
$$;

REVOKE ALL ON FUNCTION app.cancel_invitation_email_on_accept()
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.revoke_invitation(uuid)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION app.revoke_invitation(uuid) TO app_api;
