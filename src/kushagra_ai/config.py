"""Centralized environment configuration for the AI Engineering portfolio."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Application settings resolved from environment variables."""

    auth_provider: str
    auth_server_url: str
    auth_file: Path
    github_client_id: str
    auto_open_safari: bool
    llm_base_url: str
    llm_model: str
    llm_mode: str

    @classmethod
    def from_env(cls) -> "Settings":
        default_auth = Path.home() / ".local" / "share" / "kushagra-ai" / "auth.json"
        raw_auth = os.getenv("KUSHAGRA_AUTH_FILE", str(default_auth))
        return cls(
            auth_provider=os.getenv("KUSHAGRA_AUTH_PROVIDER", "local").strip().lower(),
            auth_server_url=os.getenv("KUSHAGRA_AUTH_SERVER_URL", "http://127.0.0.1:8787").rstrip("/"),
            auth_file=Path(raw_auth).expanduser(),
            github_client_id=os.getenv("GITHUB_CLIENT_ID", "").strip(),
            auto_open_safari=os.getenv("KUSHAGRA_AUTO_OPEN_SAFARI", "true").lower() in {"1", "true", "yes"},
            llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "qwen2.5:7b-instruct"),
            llm_mode=os.getenv("LLM_MODE", "deterministic_fallback").strip().lower(),
        )
