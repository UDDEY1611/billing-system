"""Google OpenID Connect authorization-code flow helpers."""

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

import httpx
import jwt

from config.settings import settings

logger = logging.getLogger("snack_city.auth.google")

GOOGLE_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_ENDPOINT = "https://www.googleapis.com/oauth2/v3/certs"
OAUTH_STATE_MAX_AGE = 600
PENDING_IDENTITY_MAX_AGE = 900
_GOOGLE_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


class GoogleOAuthError(Exception):
    """A safe, user-presentable Google sign-in failure."""


@dataclass(frozen=True)
class GoogleAuthorizationState:
    mode: str
    state: str
    nonce: str
    code_verifier: str


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    full_name: str


def google_oauth_configuration() -> tuple[str, str, str] | None:
    client_id = settings.GOOGLE_CLIENT_ID.strip()
    client_secret = settings.GOOGLE_CLIENT_SECRET.get_secret_value().strip()
    redirect_uri = settings.GOOGLE_REDIRECT_URI.strip()
    if not client_id or not client_secret or not redirect_uri:
        return None

    parsed_uri = urlsplit(redirect_uri)
    if (
        parsed_uri.scheme not in ("http", "https")
        or not parsed_uri.netloc
        or parsed_uri.username
        or parsed_uri.password
        or parsed_uri.path.rstrip("/") != "/api/auth/google/callback"
        or parsed_uri.query
        or parsed_uri.fragment
    ):
        raise GoogleOAuthError(
            "GOOGLE_REDIRECT_URI must be an absolute URL ending in /api/auth/google/callback."
        )
    if settings.is_production and parsed_uri.scheme != "https":
        raise GoogleOAuthError("GOOGLE_REDIRECT_URI must use HTTPS in production.")

    return client_id, client_secret, redirect_uri


def _encode_signed_payload(payload: dict) -> str:
    raw_payload = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded_payload = base64.urlsafe_b64encode(raw_payload).decode("ascii").rstrip("=")
    signature = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    return encoded_payload + "." + encoded_signature


def _decode_signed_payload(value: str, purpose: str, max_age: int) -> dict:
    if not value or len(value) > 4096 or "." not in value:
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.")

    encoded_payload, encoded_signature = value.split(".", 1)
    expected_signature = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        encoded_payload.encode("ascii", errors="ignore"),
        hashlib.sha256,
    ).digest()
    expected_encoded_signature = base64.urlsafe_b64encode(expected_signature).decode("ascii").rstrip("=")
    if not hmac.compare_digest(encoded_signature, expected_encoded_signature):
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.")

    try:
        padded_payload = encoded_payload + "=" * (-len(encoded_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded_payload).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.") from exc

    if not isinstance(payload, dict) or payload.get("purpose") != purpose:
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.")
    issued_at = payload.get("iat")
    now = int(time.time())
    if (
        isinstance(issued_at, bool)
        or not isinstance(issued_at, int)
        or issued_at > now + 30
        or now - issued_at > max_age
    ):
        raise GoogleOAuthError("Google sign-in has expired. Please start again.")
    return payload


def create_google_authorization_request(mode: str) -> tuple[str, str]:
    if mode not in ("login", "register"):
        raise GoogleOAuthError("Unsupported Google sign-in action.")

    configuration = google_oauth_configuration()
    if configuration is None:
        raise GoogleOAuthError(
            "Google sign-in is not configured. Set GOOGLE_CLIENT_ID, "
            "GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI."
        )
    client_id, _, redirect_uri = configuration

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    state_cookie = _encode_signed_payload({
        "purpose": "google-oauth-state",
        "state": state,
        "nonce": nonce,
        "code_verifier": code_verifier,
        "mode": mode,
        "iat": int(time.time()),
    })
    authorization_url = GOOGLE_AUTHORIZATION_ENDPOINT + "?" + urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account consent",
    })
    return authorization_url, state_cookie


def validate_google_authorization_state(cookie_value: str | None, returned_state: str | None) -> GoogleAuthorizationState:
    payload = _decode_signed_payload(cookie_value or "", "google-oauth-state", OAUTH_STATE_MAX_AGE)
    saved_state = payload.get("state")
    mode = payload.get("mode")
    nonce = payload.get("nonce")
    code_verifier = payload.get("code_verifier")
    if (
        not isinstance(saved_state, str)
        or not isinstance(returned_state, str)
        or not hmac.compare_digest(saved_state, returned_state)
        or mode not in ("login", "register")
        or not isinstance(nonce, str)
        or not isinstance(code_verifier, str)
    ):
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.")
    return GoogleAuthorizationState(mode, saved_state, nonce, code_verifier)


def create_google_pending_identity(identity: GoogleIdentity) -> str:
    return _encode_signed_payload({
        "purpose": "google-pending-identity",
        "subject": identity.subject,
        "email": identity.email,
        "full_name": identity.full_name,
        "iat": int(time.time()),
    })


def read_google_pending_identity(cookie_value: str | None) -> GoogleIdentity | None:
    if not cookie_value:
        return None
    try:
        payload = _decode_signed_payload(
            cookie_value,
            "google-pending-identity",
            PENDING_IDENTITY_MAX_AGE,
        )
    except GoogleOAuthError:
        return None

    subject = payload.get("subject")
    email = payload.get("email")
    full_name = payload.get("full_name")
    if not isinstance(subject, str) or not subject or not isinstance(email, str) or not email:
        return None
    if not isinstance(full_name, str):
        full_name = ""
    return GoogleIdentity(subject, email, full_name)


def exchange_google_authorization_code(
    code: str,
    authorization_state: GoogleAuthorizationState,
) -> GoogleIdentity:
    configuration = google_oauth_configuration()
    if configuration is None:
        raise GoogleOAuthError(
            "Google sign-in is not configured. Set GOOGLE_CLIENT_ID, "
            "GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI."
        )
    client_id, client_secret, redirect_uri = configuration

    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            token_response = client.post(
                GOOGLE_TOKEN_ENDPOINT,
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                    "code_verifier": authorization_state.code_verifier,
                },
                headers={"Accept": "application/json"},
            )
            if token_response.status_code != 200:
                logger.warning("Google OAuth token exchange returned HTTP %s.", token_response.status_code)
                raise GoogleOAuthError("Google sign-in could not be completed. Please try again.")
            token_payload = token_response.json()
            id_token = token_payload.get("id_token") if isinstance(token_payload, dict) else None
            if not isinstance(id_token, str) or not id_token:
                raise GoogleOAuthError("Google did not return a valid identity token.")

            jwks_response = client.get(GOOGLE_JWKS_ENDPOINT, headers={"Accept": "application/json"})
            if jwks_response.status_code != 200:
                logger.warning("Google JWKS request returned HTTP %s.", jwks_response.status_code)
                raise GoogleOAuthError("Google sign-in could not be completed. Please try again.")
            jwks_payload = jwks_response.json()
            if not isinstance(jwks_payload, dict) or not isinstance(jwks_payload.get("keys"), list):
                raise GoogleOAuthError("Google returned an invalid signing-key set.")

        header = jwt.get_unverified_header(id_token)
        key_id = header.get("kid")
        if header.get("alg") != "RS256" or not isinstance(key_id, str):
            raise GoogleOAuthError("Google returned an unsupported identity token.")
        jwk = next(
            (
                item for item in jwks_payload["keys"]
                if isinstance(item, dict) and item.get("kid") == key_id
            ),
            None,
        )
        if jwk is None:
            raise GoogleOAuthError("Google returned an unrecognized signing key.")
        signing_key = jwt.PyJWK.from_dict(jwk).key
        claims = jwt.decode(
            id_token,
            signing_key,
            algorithms=["RS256"],
            audience=client_id,
            issuer="https://accounts.google.com",
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            leeway=60,
        )
    except GoogleOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError, jwt.PyJWTError) as exc:
        logger.warning("Google OIDC validation failed (%s).", type(exc).__name__)
        raise GoogleOAuthError("Google sign-in could not be completed. Please try again.") from exc

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(token_nonce, authorization_state.nonce):
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.")
    if claims.get("email_verified") is not True:
        raise GoogleOAuthError("Google must verify your email address before signing in.")
    authorized_party = claims.get("azp")
    audiences = claims.get("aud")
    if (
        (authorized_party and authorized_party != client_id)
        or (
            isinstance(audiences, list)
            and len(audiences) > 1
            and authorized_party != client_id
        )
    ):
        raise GoogleOAuthError("Google sign-in could not be verified. Please try again.")

    subject = claims.get("sub")
    email = claims.get("email")
    if (
        not isinstance(subject, str)
        or not subject
        or not isinstance(email, str)
        or len(email) > 120
        or not _GOOGLE_EMAIL_RE.fullmatch(email)
    ):
        raise GoogleOAuthError("Google did not provide a valid verified email address.")
    full_name = claims.get("name")
    if not isinstance(full_name, str) or not full_name.strip():
        given_name = claims.get("given_name")
        family_name = claims.get("family_name")
        full_name = " ".join(
            part.strip() for part in (given_name, family_name)
            if isinstance(part, str) and part.strip()
        )
    return GoogleIdentity(subject, email.strip().lower(), full_name.strip()[:100])
