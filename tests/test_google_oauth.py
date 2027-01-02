import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from config.settings import settings
from services import google_oauth
from services.google_oauth import (
    GoogleAuthorizationState,
    GoogleOAuthError,
    create_google_authorization_request,
    exchange_google_authorization_code,
    validate_google_authorization_state,
)


@pytest.fixture
def google_configuration(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "test")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", SecretStr("test-google-secret"))
    monkeypatch.setattr(
        settings,
        "GOOGLE_REDIRECT_URI",
        "https://bizflow.example/api/auth/google/callback",
    )


def _mock_google_token_exchange(monkeypatch, claims):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk.update({"kid": "google-test-key", "alg": "RS256", "use": "sig"})
    id_token = jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": "google-test-key"},
    )

    class FakeResponse:
        status_code = 200

        def __init__(self, payload):
            self.payload = payload

        def json(self):
            return self.payload

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, url, data, headers):
            assert url == google_oauth.GOOGLE_TOKEN_ENDPOINT
            assert data["client_secret"] == "test-google-secret"
            assert data["code"] == "authorization-code"
            assert data["code_verifier"] == "test-code-verifier"
            return FakeResponse({"id_token": id_token})

        def get(self, url, headers):
            assert url == google_oauth.GOOGLE_JWKS_ENDPOINT
            return FakeResponse({"keys": [public_jwk]})

    monkeypatch.setattr(google_oauth.httpx, "Client", FakeClient)


def test_google_authorization_request_uses_state_nonce_and_pkce(google_configuration):
    authorization_url, state_cookie = create_google_authorization_request("register")
    query = parse_qs(urlsplit(authorization_url).query)
    flow_state = validate_google_authorization_state(state_cookie, query["state"][0])

    assert urlsplit(authorization_url).scheme == "https"
    assert urlsplit(authorization_url).netloc == "accounts.google.com"
    assert query["response_type"] == ["code"]
    assert query["scope"] == ["openid email profile"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["prompt"] == ["select_account consent"]
    assert query["redirect_uri"] == ["https://bizflow.example/api/auth/google/callback"]
    assert "client_secret" not in query
    assert query["nonce"] == [flow_state.nonce]
    assert flow_state.mode == "register"
    verifier_digest = hashlib.sha256(flow_state.code_verifier.encode("ascii")).digest()
    expected_challenge = base64.urlsafe_b64encode(verifier_digest).decode("ascii").rstrip("=")
    assert query["code_challenge"] == [expected_challenge]

    with pytest.raises(GoogleOAuthError):
        validate_google_authorization_state(state_cookie, "invalid-state")


@pytest.mark.parametrize(
    ("environment", "redirect_uri", "message"),
    [
        ("production", "http://bizflow.example/api/auth/google/callback", "HTTPS"),
        ("test", "https://bizflow.example/login", "ending in /api/auth/google/callback"),
    ],
)
def test_google_oauth_requires_registered_secure_callback(
    google_configuration,
    monkeypatch,
    environment,
    redirect_uri,
    message,
):
    monkeypatch.setattr(settings, "ENV", environment)
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", redirect_uri)

    with pytest.raises(GoogleOAuthError, match=message):
        create_google_authorization_request("login")


def test_google_code_exchange_validates_oidc_signature_and_nonce(
    google_configuration,
    monkeypatch,
):
    authorization_state = GoogleAuthorizationState(
        mode="login",
        state="test-state",
        nonce="test-nonce",
        code_verifier="test-code-verifier",
    )
    claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-subject",
        "aud": "test-google-client",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "nonce": "test-nonce",
        "email": "Ada@example.com",
        "email_verified": True,
        "name": "Ada Example",
    }
    _mock_google_token_exchange(monkeypatch, claims)

    identity = exchange_google_authorization_code("authorization-code", authorization_state)

    assert identity.subject == "google-subject"
    assert identity.email == "ada@example.com"
    assert identity.full_name == "Ada Example"


@pytest.mark.parametrize(
    "claim_overrides",
    [
        {"nonce": "unexpected-nonce"},
        {"email_verified": False},
        {"aud": "another-google-client"},
        {"iss": "https://accounts.example"},
    ],
)
def test_google_code_exchange_rejects_untrusted_identity_claims(
    google_configuration,
    monkeypatch,
    claim_overrides,
):
    authorization_state = GoogleAuthorizationState(
        mode="login",
        state="test-state",
        nonce="test-nonce",
        code_verifier="test-code-verifier",
    )
    claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-subject",
        "aud": "test-google-client",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "nonce": "test-nonce",
        "email": "ada@example.com",
        "email_verified": True,
        "name": "Ada Example",
        **claim_overrides,
    }
    _mock_google_token_exchange(monkeypatch, claims)

    with pytest.raises(GoogleOAuthError):
        exchange_google_authorization_code("authorization-code", authorization_state)
