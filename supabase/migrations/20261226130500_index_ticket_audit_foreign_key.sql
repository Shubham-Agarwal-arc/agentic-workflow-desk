create index if not exists ticket_audit_events_ticket_id_idx
  on public.ticket_audit_events (ticket_id);
