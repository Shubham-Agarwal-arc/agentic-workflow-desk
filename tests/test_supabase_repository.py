"""Credential-free tests for Supabase Postgres repository contracts."""
from datetime import datetime, timezone
import pytest
from src.supabase_repository import SupabaseTicketRepository, _ticket

def test_ticket_mapping_matches_existing_mcp_shape():
    row={"id":12,"user":"auth-user-uuid","issue":"VPN unavailable","priority":"high",
         "status":"open","created_at":datetime(2026,12,26,tzinfo=timezone.utc),"internal":"hidden"}
    assert _ticket(row)=={"id":12,"user":"auth-user-uuid","issue":"VPN unavailable",
        "priority":"high","status":"open","created_at":"2026-12-26T00:00:00+00:00"}

def test_repository_requires_postgres_url():
    with pytest.raises(RuntimeError,match="PostgreSQL"):
        SupabaseTicketRepository("https://example.supabase.co")

@pytest.mark.parametrize("ticket_id",[0,-1,True,"12",None])
def test_rejects_invalid_ticket_ids(ticket_id):
    with pytest.raises(ValueError,match="positive integer"):
        SupabaseTicketRepository._validate_id(ticket_id)

def test_missing_database_url_fails_closed(monkeypatch):
    monkeypatch.delenv("SUPABASE_DB_URL",raising=False)
    with pytest.raises(RuntimeError,match="SUPABASE_DB_URL"):
        SupabaseTicketRepository.from_environment()


def test_ssl_cannot_be_disabled_for_a_non_loopback_database():
    with pytest.raises(RuntimeError, match="loopback"):
        SupabaseTicketRepository(
            "postgresql://test-user:test-password@db.example.test:5432/postgres",
            sslmode="disable",
        )


def test_environment_repository_keeps_tls_required_by_default(monkeypatch):
    monkeypatch.setenv(
        "SUPABASE_DB_URL",
        "postgresql://test-user:test-password@hosted.example.test:5432/postgres",
    )
    repository = SupabaseTicketRepository.from_environment()
    assert repository.sslmode == "require"
