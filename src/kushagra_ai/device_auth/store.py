"""Local credential store modeled after ~/.local/share/opencode/auth.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional

from kushagra_ai.device_auth.models import StoredAuthSession


class AuthStore:
    """Reads and writes device authentication sessions with owner-only permissions."""

    def __init__(self, auth_file: Path) -> None:
        self.auth_file = auth_file

    def load_all(self) -> Dict[str, StoredAuthSession]:
        if not self.auth_file.exists():
            return {}
        raw = json.loads(self.auth_file.read_text(encoding="utf-8"))
        return {
            provider: StoredAuthSession.model_validate(payload)
            for provider, payload in raw.items()
        }

    def get(self, provider: str = "local") -> Optional[StoredAuthSession]:
        return self.load_all().get(provider)

    def save(self, session: StoredAuthSession) -> Path:
        self.auth_file.parent.mkdir(parents=True, exist_ok=True)
        existing = {
            k: v.model_dump() for k, v in self.load_all().items()
        }
        existing[session.provider] = session.model_dump()
        self.auth_file.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(self.auth_file, 0o600)
        except OSError:
            pass
        return self.auth_file

    def delete(self, provider: Optional[str] = None) -> bool:
        if not self.auth_file.exists():
            return False
        if provider is None:
            self.auth_file.unlink()
            return True
        all_sessions = self.load_all()
        if provider not in all_sessions:
            return False
        del all_sessions[provider]
        if not all_sessions:
            self.auth_file.unlink()
        else:
            serialized = {k: v.model_dump() for k, v in all_sessions.items()}
            self.auth_file.write_text(json.dumps(serialized, indent=2) + "\n", encoding="utf-8")
        return True
