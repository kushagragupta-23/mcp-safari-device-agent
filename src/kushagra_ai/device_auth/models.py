"""Pydantic models for RFC 8628 OAuth 2.0 Device Authorization Flow."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field


class DeviceCodeResponse(BaseModel):
    """Response from OAuth 2.0 Device Authorization Endpoint (RFC 8628 Section 3.2)."""

    device_code: str
    user_code: str
    verification_uri: str
    verification_uri_complete: Optional[str] = None
    expires_in: int = 600
    interval: int = 2


class TokenResponse(BaseModel):
    """Access token response issued after user authorizes device in Safari."""

    access_token: str
    token_type: str = "Bearer"
    scope: str = "read:projects run:agents eval:write"
    expires_in: int = 86400
    account_name: str = "Kushagra Gupta"


class StoredAuthSession(BaseModel):
    """Persisted device auth session (modeled after OpenCode auth.json)."""

    provider: str
    account_name: str
    access_token: str
    token_type: str = "Bearer"
    scopes: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    expires_at: Optional[str] = None
    device_label: str = "macOS Terminal + Safari"
