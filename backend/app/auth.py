"""Who is asking? Verify the Supabase login token, then look up the user's role and region."""

import logging
import uuid
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

import jwt
import psycopg
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.db import get_profile

logger = logging.getLogger(__name__)

# Asymmetric algorithms only: never accept HS256 (key confusion) or "none".
ALGORITHMS = ["ES256", "RS256"]
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    role: str
    region_id: int | None


@lru_cache
def _jwks_client() -> jwt.PyJWKClient:
    url = f"{get_settings().supabase_url}/auth/v1/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=600, timeout=5)


def _unauthorized(detail: str = "Invalid or expired token") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def verify_token(token: str) -> dict:
    """Return the token's claims, or raise 401 (bad token) / 503 (cannot reach the key server)."""
    settings = get_settings()
    try:
        key = _jwks_client().get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=ALGORITHMS,
            audience=settings.jwt_audience,
            issuer=f"{settings.supabase_url}/auth/v1",
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
    except jwt.PyJWKClientConnectionError as error:
        logger.error("cannot reach the Supabase key server: %s", error)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in service unavailable"
        ) from error
    except jwt.PyJWTError as error:
        raise _unauthorized() from error


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    if credentials is None:
        raise _unauthorized("Missing bearer token")

    claims = verify_token(credentials.credentials)
    try:
        user_id = str(uuid.UUID(claims["sub"]))
    except ValueError as error:
        raise _unauthorized() from error

    try:
        profile = get_profile(user_id)
    except psycopg.Error as error:
        logger.error("profile lookup failed: %s", error)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Service unavailable") from error

    if profile is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has no access")
    return CurrentUser(user_id=user_id, role=profile["role"], region_id=profile["region_id"])
