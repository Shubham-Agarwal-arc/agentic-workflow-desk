-- M3: record workspace creation and invitation-driven membership joins.
CREATE OR REPLACE FUNCTION app.audit_membership_insert()
RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  event_action text;
  event_target_type text;
  event_target_id text;
BEGIN
  IF NEW.user_id = app.uid() THEN
    IF NEW.role = 'owner' THEN
      event_action := 'organization.created';
      event_target_type := 'organization';
      event_target_id := NEW.org_id::text;
    ELSE
      event_action := 'membership.joined';
      event_target_type := 'membership';
      event_target_id := NEW.user_id::text;
    END IF;
    INSERT INTO public.audit_events
      (org_id, actor_id, action, target_type, target_id, outcome)
    VALUES
      (NEW.org_id, NEW.user_id, event_action, event_target_type, event_target_id, 'success');
  END IF;
  RETURN NEW;
END
$$;

CREATE TRIGGER memberships_audit_insert
AFTER INSERT ON public.memberships
FOR EACH ROW
EXECUTE FUNCTION app.audit_membership_insert();

REVOKE ALL ON FUNCTION app.audit_membership_insert()
  FROM PUBLIC, anon, authenticated;
