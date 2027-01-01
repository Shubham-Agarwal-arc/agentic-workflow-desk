-- M3 defense-in-depth: new tables do not inherit the M2 browser-role revoke.
REVOKE ALL PRIVILEGES ON public.user_idempotency_keys
  FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_idempotency_keys TO app_api;
