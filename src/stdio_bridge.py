"""Stdio JSON-RPC 2.0 bridge so Antigravity can auto-mount Project 6 MCP tools."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from kushagra_ai.config import Settings
from kushagra_ai.device_auth.store import AuthStore
from mcp_server import ScopedMCPServer


def run_stdio_loop() -> None:
    """Read newline-delimited MCP JSON-RPC requests from stdin and respond on stdout."""
    settings = Settings.from_env()
    server = ScopedMCPServer(workspace_root=ROOT, auth_store=AuthStore(settings.auth_file))
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        response = server.handle_jsonrpc(raw)
        sys.stdout.write(response + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    run_stdio_loop()
