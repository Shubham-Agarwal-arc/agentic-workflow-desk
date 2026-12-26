"""Supabase Auth boundary tests with a mocked Auth user endpoint."""
import asyncio
import json
from types import SimpleNamespace
import pytest
from starlette.requests import Request
from src import web_app

def _request(token="valid-access-token"):
    return Request({"type":"http","method":"POST","path":"/api/chat",
        "headers":[(b"authorization",f"Bearer {token}".encode())]})

@pytest.fixture
def supabase_auth(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL","https://example-project.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY","sb_publishable_test_key")
    monkeypatch.setenv("ALLOWED_HOSTS","testserver,localhost")
    monkeypatch.setenv("ENVIRONMENT","test")
    calls=[]
    class Response:
        def __enter__(self): return self
        def __exit__(self,*args): return None
        def read(self,size): return json.dumps({"id":"7c6f5c3e-2f19-4db4-a12e-1ef0bff0b001","aud":"authenticated"}).encode()
    def fake_urlopen(request,timeout):
        calls.append((request.full_url,request.headers,timeout))
        return Response()
    monkeypatch.setattr(web_app,"urlopen",fake_urlopen)
    return calls

def test_valid_supabase_access_token_resolves_verified_user(supabase_auth):
    subject=web_app._verified_identity(_request())
    assert subject=="7c6f5c3e-2f19-4db4-a12e-1ef0bff0b001"
    assert supabase_auth[0][0].endswith("/auth/v1/user")
    assert supabase_auth[0][2]==5

def test_missing_bearer_token_is_rejected(supabase_auth):
    with pytest.raises(PermissionError): web_app._verified_identity(_request(""))

def test_invalid_user_id_is_rejected(monkeypatch,supabase_auth):
    class Response:
        def __enter__(self): return self
        def __exit__(self,*args): return None
        def read(self,size): return b'{"id":"not-a-uuid"}'
    monkeypatch.setattr(web_app,"urlopen",lambda request,timeout:Response())
    with pytest.raises(PermissionError): web_app._verified_identity(_request())

def test_supabase_configuration_requires_https(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL","http://example-project.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY","sb_publishable_test")
    monkeypatch.setenv("ENVIRONMENT","production")
    with pytest.raises(RuntimeError,match="HTTPS"): web_app._validate_auth_configuration()

def test_supabase_configuration_accepts_modern_publishable_key(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL","https://example-project.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY","sb_publishable_test")
    monkeypatch.setenv("ENVIRONMENT","production")
    web_app._validate_auth_configuration()

def test_host_config_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS","*")
    with pytest.raises(RuntimeError): web_app._allowed_hosts()

def test_body_limit_before_full_buffering():
    class FakeRequest:
        headers={}
        async def stream(self):
            yield b"x"*5000
            yield b"y"*5000
    with pytest.raises(OverflowError): asyncio.run(web_app._read_limited_body(FakeRequest()))

def test_frontend_origin_allowlist_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="explicit origins"):
        web_app._allowed_origins()


def test_frontend_origin_allowlist_accepts_exact_https_origin(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGINS", "https://desk.example.com")
    assert web_app._allowed_origins() == ["https://desk.example.com"]
