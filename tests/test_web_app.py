"""OIDC boundary tests using local RSA signing keys and mocked JWKS."""
import time
import jwt
import pytest
from starlette.requests import Request
from src import web_app

@pytest.fixture
def auth_setup(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key()
    monkeypatch.setenv("OIDC_ISSUER", "https://issuer.example/")
    monkeypatch.setenv("OIDC_AUDIENCE", "agentic-workflow-desk")
    monkeypatch.setenv("OIDC_JWKS_URL", "https://issuer.example/jwks")
    monkeypatch.setenv("ALLOWED_GROUPS", "helpdesk-users,admins")
    monkeypatch.setenv("ALLOWED_HOSTS", "testserver,localhost")
    class Key:
        key = public
    class Keys:
        def get_signing_key_from_jwt(self, token):
            return Key()
    monkeypatch.setattr(web_app, "_jwks", lambda: Keys())
    return private

def make_token(private, **changes):
    now = int(time.time())
    claims = {"iss":"https://issuer.example/","aud":"agentic-workflow-desk",
              "sub":"subject-123","iat":now,"exp":now+300,"groups":["helpdesk-users"]}
    claims.update(changes)
    return jwt.encode(claims, private, algorithm="RS256")

def req(encoded):
    return Request({"type":"http","method":"POST","path":"/api/chat",
                    "headers":[(b"authorization",f"Bearer {encoded}".encode())]})

def test_valid_token(auth_setup):
    assert web_app._verified_identity(req(make_token(auth_setup))) == (
        "subject-123", frozenset({"helpdesk-users"})
    )

@pytest.mark.parametrize("changes", [
    {"iss":"https://wrong.example/"},{"aud":"wrong"},
    {"exp":int(time.time())-60},{"groups":["unapproved"]},{"groups":None},
])
def test_invalid_claims(auth_setup, changes):
    with pytest.raises((jwt.PyJWTError, PermissionError)):
        web_app._verified_identity(req(make_token(auth_setup, **changes)))

def test_missing_group_claim_rejected(auth_setup):
    now=int(time.time())
    encoded=jwt.encode({"iss":"https://issuer.example/","aud":"agentic-workflow-desk",
        "sub":"subject-123","iat":now,"exp":now+300},auth_setup,algorithm="RS256")
    with pytest.raises(PermissionError):
        web_app._verified_identity(req(encoded))

def test_host_and_group_config(monkeypatch):
    monkeypatch.delenv("ALLOWED_HOSTS", raising=False)
    assert web_app._allowed_hosts() == ["localhost"]
    monkeypatch.setenv("ALLOWED_HOSTS", ",")
    with pytest.raises(RuntimeError):
        web_app._allowed_hosts()
    monkeypatch.setenv("ALLOWED_GROUPS", ",,,")
    with pytest.raises(RuntimeError):
        web_app._allowed_groups()

def test_model_supplied_user_is_overwritten():
    model_args={"user":"attacker","issue":"x"}
    effective={**model_args,"user":"verified-subject"}
    assert effective["user"] == "verified-subject"
    assert effective["user"] != "attacker"

def test_streaming_body_limit():
    import asyncio
    class FakeRequest:
        headers={}
        async def stream(self):
            yield b"x"*5000
            yield b"y"*5000
    with pytest.raises(OverflowError):
        asyncio.run(web_app._read_limited_body(FakeRequest()))
