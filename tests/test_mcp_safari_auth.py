"""Tests for Project 6: Safari OAuth Device Auth (RFC 8628) + Scoped MCP Server."""

import json
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from kushagra_ai.device_auth.client import DeviceAuthClient
from kushagra_ai.device_auth.models import StoredAuthSession
from kushagra_ai.device_auth.server import create_device_auth_app
from kushagra_ai.device_auth.store import AuthStore
from mcp_server import ScopedMCPServer

ROOT = Path(__file__).resolve().parent.parent


def test_safari_device_auth_and_mcp_gate(tmp_path: Path) -> None:
    app = create_device_auth_app(default_account="Kushagra Gupta")
    api = TestClient(app)
    assert api.get("/").status_code == 200
    assert api.get("/health").json() == {"status": "ok"}
    assert api.get("/openapi.json").status_code == 200
    assert len(api.get("/mcp/tools").json()["tools"]) == 5
    store = AuthStore(tmp_path / "auth.json")
    mcp = ScopedMCPServer(workspace_root=ROOT, auth_store=store)

    unauth = json.loads(
        mcp.handle_jsonrpc(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_workspace_files"}})
        )
    )
    assert "error" in unauth

    def simulated_safari(url: str) -> str:
        user_code = parse_qs(urlparse(url).query)["user_code"][0]

        def _approve() -> None:
            res = api.post(
                "/device/verify",
                data={"user_code": user_code, "account_name": "Kushagra Gupta", "decision": "approve"},
            )
            assert res.status_code == 200

        threading.Thread(target=_approve, daemon=True).start()
        return "Safari"

    client = DeviceAuthClient(
        store=store,
        provider="local",
        base_url="http://testserver",
        http_client=api,  # type: ignore[arg-type]
        browser_opener=simulated_safari,
        clipboard_fn=lambda _c: True,
    )
    session = client.authenticate(account_name="Kushagra Gupta", timeout_seconds=10.0)
    assert isinstance(session, StoredAuthSession)

    authed = json.loads(
        mcp.handle_jsonrpc(
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_workspace_files"}})
        )
    )
    assert authed["result"]["account"] == "Kushagra Gupta"
    assert "src" in authed["result"]["entries"]

    search_resp = json.loads(
        mcp.handle_jsonrpc(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "search_workspace", "arguments": {"query": "RFC 8628"}},
                }
            )
        )
    )
    assert len(search_resp["result"]["matches"]) >= 1

    diag_resp = json.loads(
        mcp.handle_jsonrpc(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "run_repo_diagnostics", "arguments": {}},
                }
            )
        )
    )
    assert diag_resp["result"]["status"] == "healthy"
    assert diag_resp["result"]["python_files"] >= 5
