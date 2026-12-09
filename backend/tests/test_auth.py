import base64
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app import auth
from app.main import app

ISSUER = "http://auth.test/auth/v1"
USER_ID = "11265e05-1e9a-52a4-8339-e4b7c0dd7d1f"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def make_token(key=KEY, algorithm="ES256", **overrides) -> str:
    claims = {
        "iss": ISSUER,
        "aud": "authenticated",
        "sub": USER_ID,
        "exp": int(time.time()) + 600,
    }
    claims.update(overrides)
    present = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(present, key, algorithm=algorithm)


class FakeJwks:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=KEY.public_key())


@pytest.fixture(autouse=True)
def fake_supabase(monkeypatch):
    settings = SimpleNamespace(supabase_url="http://auth.test", jwt_audience="authenticated")
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(auth, "_jwks_client", lambda: FakeJwks())


def credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def status_of(call) -> int:
    with pytest.raises(HTTPException) as error:
        call()
    return error.value.status_code


# --- token verification ---------------------------------------------------------------


def test_valid_token_is_accepted():
    assert auth.verify_token(make_token())["sub"] == USER_ID


@pytest.mark.parametrize(
    "token",
    [
        make_token(exp=int(time.time()) - 10),
        make_token(aud="anon"),
        make_token(iss="http://evil.test/auth/v1"),
        make_token(key=OTHER_KEY),
        make_token(exp=None),
        make_token(sub=None),
        "not-a-token",
    ],
    ids=["expired", "audience", "issuer", "wrong-key", "no-exp", "no-sub", "garbage"],
)
def test_bad_tokens_are_rejected_with_401(token):
    assert status_of(lambda: auth.verify_token(token)) == 401


def test_unsigned_token_is_rejected():
    claims = {"iss": ISSUER, "aud": "authenticated", "sub": USER_ID, "exp": 9999999999}
    token = jwt.encode(claims, None, algorithm="none")
    assert status_of(lambda: auth.verify_token(token)) == 401


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def test_hs256_token_signed_with_the_public_key_is_rejected():
    """Algorithm-confusion attack, hand-made because PyJWT refuses to build it."""
    public_pem = KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = {"iss": ISSUER, "aud": "authenticated", "sub": USER_ID, "exp": 9999999999}
    body = _b64(json.dumps(claims).encode())
    signature = hmac.new(public_pem, f"{header}.{body}".encode(), hashlib.sha256).digest()

    forged = f"{header}.{body}.{_b64(signature)}"

    assert status_of(lambda: auth.verify_token(forged)) == 401


def test_unreachable_key_server_is_503_not_401(monkeypatch):
    class Down:
        def get_signing_key_from_jwt(self, token):
            raise jwt.PyJWKClientConnectionError("down")

    monkeypatch.setattr(auth, "_jwks_client", lambda: Down())
    assert status_of(lambda: auth.verify_token(make_token())) == 503


# --- current user ---------------------------------------------------------------------


def test_missing_header_is_401():
    assert status_of(lambda: auth.get_current_user(None)) == 401


def test_known_user_gets_role_and_region(monkeypatch):
    profile = {"role": "regional_manager", "region_id": 1}
    monkeypatch.setattr(auth, "get_profile", lambda user_id: profile)

    user = auth.get_current_user(credentials(make_token()))

    assert user == auth.CurrentUser(USER_ID, "regional_manager", 1)


def test_valid_token_without_a_profile_is_403(monkeypatch):
    monkeypatch.setattr(auth, "get_profile", lambda user_id: None)
    assert status_of(lambda: auth.get_current_user(credentials(make_token()))) == 403


def test_non_uuid_subject_is_401():
    token = make_token(sub="not-a-uuid")
    assert status_of(lambda: auth.get_current_user(credentials(token))) == 401


def test_database_failure_is_503(monkeypatch):
    def broken(user_id):
        raise psycopg.OperationalError("db down")

    monkeypatch.setattr(auth, "get_profile", broken)
    assert status_of(lambda: auth.get_current_user(credentials(make_token()))) == 503


# --- endpoints ------------------------------------------------------------------------

client = TestClient(app)


def test_me_requires_a_token():
    assert client.get("/me").status_code == 401


def test_me_returns_the_users_role_and_region(monkeypatch):
    profile = {"role": "regional_manager", "region_id": 3}
    monkeypatch.setattr(auth, "get_profile", lambda user_id: profile)
    monkeypatch.setattr("app.main.run_query", lambda sql, *, region_id: [{"name": "East"}])

    response = client.get("/me", headers={"Authorization": f"Bearer {make_token()}"})

    assert response.json() == {"role": "regional_manager", "region_id": 3, "region_name": "East"}


def test_me_for_an_admin_has_no_region(monkeypatch):
    monkeypatch.setattr(auth, "get_profile", lambda user_id: {"role": "admin", "region_id": None})

    response = client.get("/me", headers={"Authorization": f"Bearer {make_token()}"})

    assert response.json() == {"role": "admin", "region_id": None, "region_name": None}
