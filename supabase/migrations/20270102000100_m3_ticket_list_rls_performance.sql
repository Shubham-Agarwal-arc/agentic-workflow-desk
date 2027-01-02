-- M3 ticket-list hot path: evaluate stable tenant context once per statement.
-- Calling the SECURITY DEFINER app.role() function in a row policy can otherwise
-- repeat the membership lookup for every candidate ticket row.
DROP POLICY IF EXISTS tickets_read ON public.tickets;

CREATE POLICY tickets_read ON public.tickets
FOR SELECT TO app_api
USING (
  org_id = (SELECT app.org_id())
  AND (SELECT app.role()) IS NOT NULL
  AND (
    requester_id = (SELECT app.uid())
    OR (SELECT app.role()) IN ('agent', 'admin', 'owner')
  )
);
