-- M3: allow services to validate an assignee role without widening membership SELECT RLS.
CREATE OR REPLACE FUNCTION app.is_active_staff_member(target_user_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.memberships AS m
        WHERE m.org_id = app.org_id()
          AND m.user_id = target_user_id
          AND m.status = 'active'
          AND m.role IN ('agent', 'admin', 'owner')
    )
$$;

REVOKE ALL ON FUNCTION app.is_active_staff_member(uuid)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION app.is_active_staff_member(uuid) TO app_api;
