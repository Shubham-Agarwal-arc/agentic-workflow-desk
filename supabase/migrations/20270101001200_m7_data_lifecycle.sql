-- M7 email outbox worker: only the dedicated app_worker role can claim/update rows.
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
GRANT USAGE ON SCHEMA public TO app_worker;
GRANT SELECT, UPDATE ON public.email_outbox TO app_worker;
