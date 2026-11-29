"""Scoped MCP-style tool server and terminal agent gated by OpenCode-style Device Auth."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field

from kushagra_ai.device_auth.models import StoredAuthSession
from kushagra_ai.device_auth.store import AuthStore


@dataclass(frozen=True)
class MCPToolSpec:
    """Declarative MCP tool metadata with required OAuth scope."""

    name: str
    description: str
    required_scope: str
    handler: Callable[[Dict[str, Any]], Dict[str, Any]]


class MCPToolCallRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class ScopedMCPServer:
    """FastMCP-compatible tool registry enforcing OAuth Device Auth scopes."""

    def __init__(self, workspace_root: Path, auth_store: AuthStore) -> None:
        self.workspace_root = workspace_root
        self.auth_store = auth_store
        self._tools: Dict[str, MCPToolSpec] = {
            "list_workspace_files": MCPToolSpec(
                name="list_workspace_files",
                description="List source and doc directories in the repository.",
                required_scope="read:projects",
                handler=self._tool_list_files,
            ),
            "read_project_doc": MCPToolSpec(
                name="read_project_doc",
                description="Read a markdown doc inside docs/ or README.md (path-traversal safe).",
                required_scope="read:projects",
                handler=self._tool_read_doc,
            ),
            "check_auth_session": MCPToolSpec(
                name="check_auth_session",
                description="Inspect current Safari Device Authentication session.",
                required_scope="read:projects",
                handler=self._tool_check_auth,
            ),
        }

    def list_tools(self) -> List[Dict[str, str]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "required_scope": t.required_scope,
            }
            for t in self._tools.values()
        ]

    def _require_session(self, required_scope: str, provider: str = "local") -> StoredAuthSession:
        session = self.auth_store.get(provider=provider)
        if session is None:
            raise PermissionError(
                "No Safari device auth session found. Run `kushagra-ai auth activate` first."
            )
        if required_scope not in session.scopes:
            raise PermissionError(
                f"Token missing required scope '{required_scope}'. Present: {session.scopes}"
            )
        return session

    def call_tool(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        provider: str = "local",
    ) -> Dict[str, Any]:
        spec = self._tools.get(tool_name)
        if spec is None:
            raise KeyError(f"Unknown MCP tool: {tool_name}")
        session = self._require_session(spec.required_scope, provider=provider)
        payload = dict(arguments or {})
        payload["_account"] = session.account_name
        return spec.handler(payload)

    def _tool_list_files(self, args: Dict[str, Any]) -> Dict[str, Any]:
        entries = sorted(
            p.name
            for p in self.workspace_root.iterdir()
            if not p.name.startswith(".") and p.name != "__pycache__"
        )
        return {"account": args["_account"], "entries": entries, "count": len(entries)}

    def _tool_read_doc(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = str(args.get("relative_path", "README.md"))
        candidate = (self.workspace_root / rel).resolve()
        root_resolved = self.workspace_root.resolve()
        if not str(candidate).startswith(str(root_resolved)):
            raise PermissionError("Path traversal blocked.")
        if not candidate.exists() or not candidate.is_file():
            raise FileNotFoundError(f"File not found: {rel}")
        text = candidate.read_text(encoding="utf-8")
        return {"path": rel, "preview": text[:600], "length": len(text)}

    def _tool_check_auth(self, args: Dict[str, Any]) -> Dict[str, Any]:
        session = self.auth_store.get("local")
        return {
            "authenticated": session is not None,
            "account": session.account_name if session else None,
            "scopes": session.scopes if session else [],
        }

    def handle_jsonrpc(self, request_json: str) -> str:
        """Handle standard MCP JSON-RPC 2.0 `tools/list` and `tools/call` frames."""
        req = json.loads(request_json)
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}
        try:
            if method == "tools/list":
                result: Any = {"tools": self.list_tools()}
            elif method == "tools/call":
                result = self.call_tool(
                    tool_name=params["name"],
                    arguments=params.get("arguments", {}),
                )
            else:
                raise ValueError(f"Unsupported MCP method: {method}")
            return json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result})
        except Exception as exc:
            return json.dumps({"jsonrpc": "2.0", "id": req_id, "error": {"message": str(exc)}})
