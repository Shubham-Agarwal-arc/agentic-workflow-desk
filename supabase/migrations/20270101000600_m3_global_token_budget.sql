-- M3 global daily token-budget accounting. Only narrow SECURITY DEFINER
-- functions are executable by app_api; the tables are never directly exposed.
CREATE TABLE public.platform_daily_usage (
  day date PRIMARY KEY,
  reserved_tokens bigint NOT NULL DEFAULT 0 CHECK (reserved_tokens >= 0),
  actual_tokens bigint NOT NULL DEFAULT 0 CHECK (actual_tokens >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE public.platform_token_reservations (
  id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
  day date NOT NULL REFERENCES public.platform_daily_usage(day) ON DELETE CASCADE,
  org_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
  actor_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  reserved_tokens bigint NOT NULL CHECK (reserved_tokens > 0),
  actual_tokens bigint,
  settled_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((settled_at IS NULL AND actual_tokens IS NULL)
      OR (settled_at IS NOT NULL AND actual_tokens IS NOT NULL AND actual_tokens >= 0))
);

CREATE INDEX platform_token_reservations_open_idx
  ON public.platform_token_reservations (day, created_at)
  WHERE settled_at IS NULL;

ALTER TABLE public.platform_daily_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.platform_daily_usage FORCE ROW LEVEL SECURITY;
ALTER TABLE public.platform_token_reservations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.platform_token_reservations FORCE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON public.platform_daily_usage, public.platform_token_reservations
  FROM PUBLIC, anon, authenticated, app_api;

CREATE OR REPLACE FUNCTION app.reserve_global_token_budget(
  p_daily_budget bigint,
  p_reserved_tokens bigint
)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  actor uuid := app.uid();
  organization uuid := app.org_id();
  today date := current_date;
  reservation uuid;
BEGIN
  IF actor IS NULL OR organization IS NULL OR NOT app.is_member(actor) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  IF p_daily_budget < 1 OR p_reserved_tokens < 1 OR p_reserved_tokens > p_daily_budget THEN
    RAISE EXCEPTION 'Invalid token budget reservation' USING ERRCODE = '22023';
  END IF;
  INSERT INTO public.platform_daily_usage(day) VALUES (today)
  ON CONFLICT (day) DO NOTHING;
  UPDATE public.platform_daily_usage
     SET reserved_tokens = reserved_tokens + p_reserved_tokens,
         updated_at = now()
   WHERE day = today
     AND actual_tokens + reserved_tokens + p_reserved_tokens <= p_daily_budget;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Global daily token budget exhausted' USING ERRCODE = '54000';
  END IF;
  INSERT INTO public.platform_token_reservations
    (day, org_id, actor_id, reserved_tokens)
  VALUES (today, organization, actor, p_reserved_tokens)
  RETURNING id INTO reservation;
  RETURN reservation;
END
$$;

CREATE OR REPLACE FUNCTION app.settle_global_token_budget(
  p_reservation_id uuid,
  p_actual_tokens bigint
)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  reservation public.platform_token_reservations%ROWTYPE;
BEGIN
  IF app.uid() IS NULL OR app.org_id() IS NULL OR NOT app.is_member(app.uid()) THEN
    RAISE EXCEPTION 'Active organization membership required' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO reservation
    FROM public.platform_token_reservations
   WHERE id = p_reservation_id
     AND org_id = app.org_id()
     AND actor_id = app.uid()
   FOR UPDATE;
  IF NOT FOUND OR reservation.settled_at IS NOT NULL THEN
    RAISE EXCEPTION 'Token reservation is invalid or already settled' USING ERRCODE = '22023';
  END IF;
  IF p_actual_tokens < 0 OR p_actual_tokens > reservation.reserved_tokens THEN
    RAISE EXCEPTION 'Actual token count exceeds reservation' USING ERRCODE = '22023';
  END IF;
  UPDATE public.platform_daily_usage
     SET reserved_tokens = reserved_tokens - reservation.reserved_tokens,
         actual_tokens = actual_tokens + p_actual_tokens,
         updated_at = now()
   WHERE day = reservation.day;
  UPDATE public.platform_token_reservations
     SET actual_tokens = p_actual_tokens, settled_at = now()
   WHERE id = p_reservation_id;
END
$$;

REVOKE ALL ON FUNCTION app.reserve_global_token_budget(bigint, bigint)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION app.settle_global_token_budget(uuid, bigint)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION app.reserve_global_token_budget(bigint, bigint) TO app_api;
GRANT EXECUTE ON FUNCTION app.settle_global_token_budget(uuid, bigint) TO app_api;
