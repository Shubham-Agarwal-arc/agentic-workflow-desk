-- M1: audit records must be able to describe lookups of missing resources.
-- Keep the actor in subject and store the requested resource identifier as text.
BEGIN;

ALTER TABLE public.ticket_audit_events
  ADD COLUMN IF NOT EXISTS target_id text;

-- Preserve all existing audit references before removing the foreign-key column.
UPDATE public.ticket_audit_events
SET target_id = ticket_id::text
WHERE target_id IS NULL AND ticket_id IS NOT NULL;

ALTER TABLE public.ticket_audit_events
  ADD CONSTRAINT ticket_audit_events_target_id_length_check
  CHECK (
    target_id IS NULL
    OR char_length(btrim(target_id)) BETWEEN 1 AND 200
  );

ALTER TABLE public.ticket_audit_events
  DROP CONSTRAINT IF EXISTS ticket_audit_events_ticket_id_fkey;

DROP INDEX IF EXISTS public.ticket_audit_events_ticket_id_idx;

ALTER TABLE public.ticket_audit_events
  DROP COLUMN ticket_id;

CREATE INDEX ticket_audit_events_target_id_idx
  ON public.ticket_audit_events (target_id)
  WHERE target_id IS NOT NULL;

COMMIT;
