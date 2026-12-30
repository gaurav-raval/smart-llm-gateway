"""API key authentication helpers for client and admin routes.

Client routes use `GATEWAY_API_KEY`; admin dashboard routes use `ADMIN_API_KEY`.
Keys are compared in constant time and are never logged in full.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings


def _extract_api_key(request: Request) -> Optional[str]:
    """Read an API key from `Authorization: Bearer <key>` or `X-API-Key`."""
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return None

    x_api_key = request.headers.get("X-API-Key")
    if x_api_key:
        return x_api_key.strip()

    return None


def scope_id_from_key(raw_key: str) -> str:
    """Return a short non-reversible identifier for cache/rate-limit scoping.

    This avoids storing or logging raw API keys in Redis or SQLite.
    """
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    return f"key_{digest[:12]}"


def _verify_key(provided: Optional[str], expected: str, detail: str) -> str:
    if not provided or not expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return scope_id_from_key(provided)


async def require_gateway_api_key(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str:
    """FastAPI dependency protecting client inference routes."""
    provided = _extract_api_key(request)
    return _verify_key(
        provided=provided,
        expected=settings.gateway_api_key,
        detail="Invalid or missing gateway API key.",
    )


async def require_admin_api_key(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str:
    """FastAPI dependency protecting admin metrics and history routes."""
    provided = _extract_api_key(request)
    return _verify_key(
        provided=provided,
        expected=settings.admin_api_key,
        detail="Invalid or missing admin API key.",
    )
