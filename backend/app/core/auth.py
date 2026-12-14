"""Supabase JWT verification.

Supports both signing schemes used by Supabase:
* HS256 with the project's JWT secret (legacy projects)          -> SUPABASE_JWT_SECRET
* asymmetric keys (ES256 / RS256) published as JWKS (new default) -> <SUPABASE_URL>/auth/v1/.well-known/jwks.json
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt
from jwt import PyJWKClient

from app.core.config import get_settings

_ASYMMETRIC_ALGS = ["ES256", "RS256", "EdDSA"]


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    email: str
    raw: dict


@lru_cache
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True, lifespan=get_settings().supabase_jwks_cache_seconds, timeout=5)


def decode_token(token: str) -> TokenClaims:
    settings = get_settings()
    if not settings.supabase_url and not settings.supabase_jwt_secret:
        raise AuthError("Authentication is not configured")
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AuthError("Malformed token") from exc
    alg = header.get("alg")
    options = {"require": ["exp", "sub", "aud"]}
    issuer = f"{settings.supabase_url}/auth/v1" if settings.supabase_url else None
    try:
        if alg == "HS256":
            if not settings.supabase_jwt_secret:
                raise AuthError("HS256 tokens are not accepted")
            claims = jwt.decode(
                token, settings.supabase_jwt_secret, algorithms=["HS256"],
                audience=settings.supabase_jwt_audience, issuer=issuer, options=options, leeway=30,
            )
        elif alg in _ASYMMETRIC_ALGS:
            if not settings.supabase_url:
                raise AuthError("JWKS is not configured")
            key = _jwks_client(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json").get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token, key.key, algorithms=_ASYMMETRIC_ALGS,
                audience=settings.supabase_jwt_audience, issuer=issuer, options=options, leeway=30,
            )
        else:
            raise AuthError("Unsupported token algorithm")
    except AuthError:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Token expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid token") from exc
    except Exception as exc:  # noqa: BLE001 - JWKS fetch failures etc.
        raise AuthError("Token could not be verified") from exc

    if claims.get("role") != "authenticated" or claims.get("is_anonymous"):
        raise AuthError("Not an authenticated user session")
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise AuthError("Invalid subject") from exc
    email = (claims.get("email") or "").strip().lower()
    if not email:
        raise AuthError("Token has no e-mail")
    return TokenClaims(user_id=user_id, email=email, raw=claims)
