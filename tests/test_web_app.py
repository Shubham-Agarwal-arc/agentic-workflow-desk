"""OIDC boundary tests using generated RSA keys and mocked JWKS."""
import asyncio,time
import jwt,pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.requests import Request
from src import web_app

@pytest.fixture
def auth_setup(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    public=private.public_key()
    for k,v in {"OIDC_ISSUER":"https://issuer.example/","OIDC_AUDIENCE":"agentic-workflow-desk",
        "OIDC_JWKS_URL":"https://issuer.example/jwks","ALLOWED_GROUPS":"helpdesk-users,admins",
        "ALLOWED_HOSTS":"testserver,localhost","ENVIRONMENT":"test"}.items(): monkeypatch.setenv(k,v)
    class Key: key=public
    class Keys:
        def get_signing_key_from_jwt(self,token): return Key()
    monkeypatch.setattr(web_app,"_jwks",lambda:Keys())
    return private

def token(private,**changes):
    now=int(time.time()); claims={"iss":"https://issuer.example/","aud":"agentic-workflow-desk",
        "sub":"subject-123","iat":now,"exp":now+300,"groups":["helpdesk-users"]}; claims.update(changes)
    return jwt.encode(claims,private,algorithm="RS256")

def request_for(encoded):
    return Request({"type":"http","method":"POST","path":"/api/chat","headers":[(b"authorization",("Bearer "+encoded).encode())]})

def test_valid_token(auth_setup):
    assert web_app._verified_identity(request_for(token(auth_setup)))==("subject-123",frozenset({"helpdesk-users"}))

@pytest.mark.parametrize("changes",[{"iss":"https://wrong.example/"},{"aud":"wrong"},{"exp":int(time.time())-60},{"groups":["unapproved"]},{"groups":None}])
def test_invalid_claims(auth_setup,changes):
    with pytest.raises((jwt.PyJWTError,PermissionError)): web_app._verified_identity(request_for(token(auth_setup,**changes)))

def test_missing_group_claim(auth_setup):
    now=int(time.time()); encoded=jwt.encode({"iss":"https://issuer.example/","aud":"agentic-workflow-desk",
        "sub":"subject-123","iat":now,"exp":now+300},auth_setup,algorithm="RS256")
    with pytest.raises(PermissionError): web_app._verified_identity(request_for(encoded))

def test_configuration_rejects_http_in_production(monkeypatch):
    for k,v in {"ENVIRONMENT":"production","OIDC_ISSUER":"http://issuer/","OIDC_JWKS_URL":"http://issuer/jwks",
        "OIDC_AUDIENCE":"desk","ALLOWED_GROUPS":"users","ALLOWED_HOSTS":"localhost"}.items(): monkeypatch.setenv(k,v)
    with pytest.raises(RuntimeError,match="HTTPS"): web_app._validate_oidc_configuration()

def test_host_and_group_config(monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS",",")
    with pytest.raises(RuntimeError): web_app._allowed_hosts()
    monkeypatch.setenv("ALLOWED_GROUPS",",,,")
    with pytest.raises(RuntimeError): web_app._allowed_groups()

def test_body_limit_before_full_buffering():
    class FakeRequest:
        headers={}
        async def stream(self): yield b"x"*5000; yield b"y"*5000
    with pytest.raises(OverflowError): asyncio.run(web_app._read_limited_body(FakeRequest()))



def test_firebase_id_token_claim_contract(auth_setup, monkeypatch):
    project_id = "agentic-workflow-desk-firebase"
    issuer = f"https://securetoken.google.com/{project_id}"
    monkeypatch.setenv("OIDC_ISSUER", issuer)
    monkeypatch.setenv("OIDC_AUDIENCE", project_id)
    monkeypatch.setenv(
        "OIDC_JWKS_URL",
        "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com",
    )
    now = int(time.time())
    encoded = jwt.encode(
        {
            "iss": issuer,
            "aud": project_id,
            "sub": "firebase-uid-123",
            "iat": now,
            "exp": now + 300,
            "groups": ["helpdesk-users"],
        },
        auth_setup,
        algorithm="RS256",
    )
    assert web_app._verified_identity(request_for(encoded)) == (
        "firebase-uid-123",
        frozenset({"helpdesk-users"}),
    )
