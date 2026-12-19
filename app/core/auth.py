"""Keycloak JWT validation and service-level authorization."""

import asyncio
from dataclasses import dataclass, field

import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient

from app.core.config import Settings, get_settings

ALGORITHMS = ["RS256", "ES256"]
_jwks_clients: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class Principal:
    subject: str
    plan: str = "free"
    roles: frozenset[str] = field(default_factory=frozenset)
    email: str | None = None

    @property
    def is_admin(self) -> bool:
        return "admin" in self.roles


def _extract_roles(claims: dict) -> frozenset[str]:
    realm_roles = claims.get("realm_access", {}).get("roles", [])
    client_roles = []
    for client in claims.get("resource_access", {}).values():
        client_roles.extend(client.get("roles", []))
    return frozenset(str(role) for role in [*realm_roles, *client_roles])


def decode_token(token: str, signing_key: object, settings: Settings) -> Principal:
    options = {"verify_aud": bool(settings.oidc_audience)}
    claims = jwt.decode(
        token,
        signing_key,
        algorithms=ALGORITHMS,
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience or None,
        options=options,
    )
    if not claims.get("sub"):
        raise jwt.InvalidTokenError("Token has no subject")
    # The Identity service is the owner of plan/entitlement data. The plan claim
    # must be populated by its Keycloak protocol mapper; Macro never queries profiles.
    return Principal(
        str(claims["sub"]), str(claims.get("plan", "free")), _extract_roles(claims), claims.get("email")
    )


async def get_current_user(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> Principal:
    if not settings.auth_enabled and settings.app_env in {"development", "test"}:
        return Principal("local-development", "pro", frozenset({"admin"}))
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        client = _jwks_clients.get(settings.oidc_jwks_url)
        if client is None:
            client = PyJWKClient(settings.oidc_jwks_url)
            _jwks_clients[settings.oidc_jwks_url] = client
        key = await asyncio.to_thread(client.get_signing_key_from_jwt, token)
        return decode_token(token, key.key, settings)
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc


async def require_not_free(principal: Principal = Depends(get_current_user)) -> Principal:
    if principal.plan == "free" and not principal.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Upgrade required")
    return principal


async def require_admin(principal: Principal = Depends(get_current_user)) -> Principal:
    if not principal.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return principal
