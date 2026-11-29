"""OpenCode-style terminal client that triggers Safari for RFC 8628 device activation."""

from __future__ import annotations

import platform
import shutil
import subprocess
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

import httpx

from kushagra_ai.device_auth.models import DeviceCodeResponse, StoredAuthSession, TokenResponse
from kushagra_ai.device_auth.store import AuthStore

DEVICE_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"


def copy_to_clipboard(text: str) -> bool:
    """Copy the user code to macOS clipboard via pbcopy when available."""
    if platform.system() != "Darwin" or not shutil.which("pbcopy"):
        return False
    try:
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
        return True
    except subprocess.SubprocessError:
        return False


def open_in_safari(url: str) -> str:
    """Open verification URL in macOS Safari (falling back to default browser elsewhere)."""
    if platform.system() == "Darwin" and shutil.which("open"):
        result = subprocess.run(["open", "-a", "Safari", url], check=False)
        if result.returncode == 0:
            return "Safari"
    opened = webbrowser.open(url)
    return "Default Browser" if opened else "Manual"


class DeviceAuthClient:
    """Terminal client implementing RFC 8628 device flow with Safari browser launch."""

    def __init__(
        self,
        store: AuthStore,
        provider: str = "local",
        base_url: str = "http://127.0.0.1:8787",
        github_client_id: str = "",
        http_client: Optional[httpx.Client] = None,
        browser_opener: Callable[[str], str] = open_in_safari,
        clipboard_fn: Callable[[str], bool] = copy_to_clipboard,
    ) -> None:
        self.store = store
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.github_client_id = github_client_id
        self._owns_client = http_client is None
        self.http = http_client or httpx.Client(timeout=15.0)
        self.browser_opener = browser_opener
        self.clipboard_fn = clipboard_fn

    def close(self) -> None:
        if self._owns_client:
            self.http.close()

    def start_device_flow(
        self,
        account_name: str = "Kushagra Gupta",
        scope: str = "read:projects run:agents eval:write",
    ) -> DeviceCodeResponse:
        """Request a device_code and user_code from the OAuth device endpoint."""
        if self.provider == "github":
            if not self.github_client_id:
                raise ValueError("GITHUB_CLIENT_ID is required when provider='github'")
            resp = self.http.post(
                "https://github.com/login/device/code",
                data={"client_id": self.github_client_id, "scope": "read:user"},
                headers={"Accept": "application/json"},
            )
        else:
            resp = self.http.post(
                f"{self.base_url}/oauth/device/code",
                data={
                    "client_id": "kushagra-ai-cli",
                    "scope": scope,
                    "account_name": account_name,
                },
            )
        resp.raise_for_status()
        payload = resp.json()
        return DeviceCodeResponse.model_validate(payload)

    def poll_for_token(
        self,
        device_info: DeviceCodeResponse,
        timeout_seconds: float = 180.0,
    ) -> TokenResponse:
        """Poll the OAuth token endpoint until the user approves or times out."""
        deadline = time.monotonic() + min(timeout_seconds, float(device_info.expires_in))
        interval = max(0.2, float(device_info.interval))

        while time.monotonic() < deadline:
            if self.provider == "github":
                resp = self.http.post(
                    "https://github.com/login/oauth/access_token",
                    data={
                        "client_id": self.github_client_id,
                        "device_code": device_info.device_code,
                        "grant_type": DEVICE_GRANT_TYPE,
                    },
                    headers={"Accept": "application/json"},
                )
            else:
                resp = self.http.post(
                    f"{self.base_url}/oauth/token",
                    data={
                        "client_id": "kushagra-ai-cli",
                        "device_code": device_info.device_code,
                        "grant_type": DEVICE_GRANT_TYPE,
                    },
                )

            data = resp.json()
            if resp.status_code == 200 and "access_token" in data:
                return TokenResponse.model_validate(data)

            error = data.get("error", "")
            if error == "authorization_pending":
                time.sleep(interval)
                continue
            if error == "slow_down":
                interval += 2.0
                time.sleep(interval)
                continue
            if error in {"access_denied", "expired_token", "invalid_grant"}:
                raise RuntimeError(f"Device authorization failed: {error}")
            raise RuntimeError(f"Unexpected OAuth response ({resp.status_code}): {data}")

        raise TimeoutError("Timed out waiting for Safari device authorization.")

    def authenticate(
        self,
        account_name: str = "Kushagra Gupta",
        open_browser: bool = True,
        timeout_seconds: float = 180.0,
        printer: Callable[[str], None] = print,
    ) -> StoredAuthSession:
        """Run the complete OpenCode-style terminal + Safari device login and save auth.json."""
        device_info = self.start_device_flow(account_name=account_name)
        target_url = device_info.verification_uri_complete or device_info.verification_uri
        copied = self.clipboard_fn(device_info.user_code)

        printer("")
        printer("╭──────────────────────────────────────────────────────────────╮")
        printer("│  Kushagra AI CLI  ·  Safari Device Authentication (RFC 8628) │")
        printer("╰──────────────────────────────────────────────────────────────╯")
        printer(f"  Provider : {self.provider}")
        printer(f"  Account  : {account_name}")
        printer(f"  URL      : {target_url}")
        printer(f"  Code     : {device_info.user_code}" + ("  (copied to clipboard)" if copied else ""))

        if open_browser:
            launched = self.browser_opener(target_url)
            printer(f"  Browser  : Opened in {launched}")
        else:
            printer("  Browser  : Auto-open disabled; open the URL above manually")

        printer("  Waiting for approval in Safari...")
        token = self.poll_for_token(device_info, timeout_seconds=timeout_seconds)

        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=token.expires_in)
        ).isoformat()
        session = StoredAuthSession(
            provider=self.provider,
            account_name=token.account_name or account_name,
            access_token=token.access_token,
            token_type=token.token_type,
            scopes=[s for s in token.scope.split() if s],
            expires_at=expires_at,
        )
        saved_path = self.store.save(session)
        printer(f"  Success  : Authenticated as {session.account_name}")
        printer(f"  Saved to : {saved_path}")
        printer("")
        return session
