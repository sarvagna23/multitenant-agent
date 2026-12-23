import re
import time
from dataclasses import dataclass

import jwt

from tenantagent import config

TENANT_ID_PATTERN = re.compile(r"^[a-z0-9_-]{1,40}$")


class AuthError(Exception):
    """Raised for any token that must not be trusted."""


@dataclass(frozen=True)
class TenantContext:
    """Who is calling. Built only from a verified token, never from request data."""
    tenant_id: str
    user_id: str


def create_token(tenant_id, user_id, ttl_seconds=None, secret=None):
    """Sign a token carrying the tenant and user. Used by the login flow and by tests."""
    now = int(time.time())
    ttl = config.TOKEN_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    claims = {"tenant": tenant_id, "sub": user_id, "iat": now, "exp": now + ttl}
    return jwt.encode(claims, secret or config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def verify_token(token, secret=None):
    """Return a TenantContext, or raise AuthError for anything wrong."""
    try:
        claims = jwt.decode(
            token,
            secret or config.JWT_SECRET,
            algorithms=[config.JWT_ALGORITHM],  # pinned, so "alg: none" is rejected
            options={"require": ["exp", "tenant", "sub"]},
        )
    except jwt.PyJWTError as error:
        raise AuthError(f"invalid token: {error}") from error

    tenant_id = claims["tenant"]
    if not isinstance(tenant_id, str) or not TENANT_ID_PATTERN.match(tenant_id):
        raise AuthError("invalid tenant id in token")
    return TenantContext(tenant_id=tenant_id, user_id=str(claims["sub"]))