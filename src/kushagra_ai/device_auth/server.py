"""RFC 8628 OAuth 2.0 Device Authorization Server with Safari verification UI."""

from __future__ import annotations

import html
import json
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from kushagra_ai.config import Settings
from kushagra_ai.device_auth.store import AuthStore


async def _read_params(request: Request) -> Dict[str, str]:
    """Parse application/x-www-form-urlencoded or JSON payloads without python-multipart."""
    raw_body = (await request.body()).decode("utf-8")
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type and raw_body.strip():
        data = json.loads(raw_body)
        return {str(k): str(v) for k, v in data.items()}
    parsed = parse_qs(raw_body, keep_blank_values=True)
    return {k: vals[0] for k, vals in parsed.items() if vals}


@dataclass
class PendingDeviceSession:
    """Tracks an active RFC 8628 device authorization session."""

    device_code: str
    user_code: str
    client_id: str
    scope: str
    account_name: str
    expires_at: float
    interval: int = 1
    status: str = "pending"  # pending | approved | denied
    access_token: Optional[str] = None


def _generate_user_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    left = "".join(secrets.choice(alphabet) for _ in range(4))
    right = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{left}-{right}"


def _render_safari_page(
    user_code: str,
    account_name: str,
    scope: str,
    message: str = "",
    state: str = "prompt",
) -> str:
    safe_code = html.escape(user_code)
    safe_account = html.escape(account_name)
    safe_scope = html.escape(scope)
    safe_msg = html.escape(message)

    banner = ""
    if safe_msg:
        color = "#10b981" if state == "approved" else "#ef4444"
        banner = (
            f'<div style="padding:12px 16px;border-radius:10px;background:{color}22;'
            f'border:1px solid {color};color:#f8fafc;margin-bottom:18px;font-size:14px;">'
            f"{safe_msg}</div>"
        )

    actions = ""
    if state != "approved":
        actions = f"""
        <form method="post" action="/device/verify" style="display:flex;flex-direction:column;gap:14px;">
          <label style="font-size:13px;color:#94a3b8;text-align:left;">
            Device Activation Code (shown in your terminal)
            <input name="user_code" value="{safe_code}" required
              style="margin-top:6px;width:100%;box-sizing:border-box;padding:12px 14px;border-radius:10px;
              border:1px solid #334155;background:#0f172a;color:#f8fafc;font-size:20px;
              letter-spacing:3px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;text-align:center;" />
          </label>
          <label style="font-size:13px;color:#94a3b8;text-align:left;">
            Account / Profile
            <input name="account_name" value="{safe_account}" required
              style="margin-top:6px;width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;
              border:1px solid #334155;background:#0f172a;color:#f8fafc;font-size:14px;" />
          </label>
          <div style="display:flex;gap:12px;margin-top:6px;">
            <button type="submit" name="decision" value="approve"
              style="flex:1;padding:12px 16px;border:none;border-radius:10px;background:#22c55e;
              color:#052e16;font-weight:700;font-size:15px;cursor:pointer;">
              Authorize Device
            </button>
            <button type="submit" name="decision" value="deny"
              style="padding:12px 16px;border:1px solid #475569;border-radius:10px;background:transparent;
              color:#cbd5e1;font-weight:600;font-size:14px;cursor:pointer;">
              Deny
            </button>
          </div>
        </form>
        """
    else:
        actions = """
        <div style="padding:14px;border-radius:10px;background:#0f172a;border:1px solid #1e293b;color:#cbd5e1;font-size:14px;">
          Device activated! You can return to your terminal — your CLI session is now authorized.
        </div>
        """

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Device Activation - Kushagra Gupta AI CLI</title>
</head>
<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
  background:radial-gradient(circle at top,#1e293b,#020617);color:#f8fafc;
  font-family:-apple-system,BlinkMacSystemFont,'SF Pro Text',sans-serif;">
  <main style="width:100%;max-width:440px;padding:28px;border-radius:18px;
    background:#0b1120ee;border:1px solid #1e293b;box-shadow:0 24px 60px rgba(0,0,0,0.45);">
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;">
      <span style="font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:#38bdf8;font-weight:700;">
        Safari Device Activation
      </span>
      <span style="font-size:12px;color:#64748b;">RFC 8628</span>
    </div>
    <h1 style="margin:0 0 8px 0;font-size:22px;">Authorize Terminal CLI</h1>
    <p style="margin:0 0 18px 0;color:#94a3b8;font-size:14px;line-height:1.5;">
      Grant your terminal session access to <strong>Kushagra Gupta's AI Portfolio &amp; MCP Tools</strong>.
    </p>
    <div style="margin-bottom:18px;padding:10px 12px;border-radius:10px;background:#0f172a;border:1px solid #1e293b;font-size:12px;color:#94a3b8;">
      Requested Scopes: <code style="color:#e2e8f0;">{safe_scope}</code>
    </div>
    {banner}
    {actions}
  </main>
</body>
</html>"""


class MCPInvokeRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, object] = {}


def create_device_auth_app(default_account: str = "Kushagra Gupta") -> FastAPI:
    """Create a FastAPI app implementing RFC 8628 Device Authorization Grant."""

    app = FastAPI(title="Kushagra AI Device Auth Server", version="0.1.0")
    sessions_by_device_code: Dict[str, PendingDeviceSession] = {}
    device_code_by_user_code: Dict[str, str] = {}

    @app.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        return HTMLResponse(
            """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MCP Agent &amp; Safari Device Auth (RFC 8628)</title></head>
<body style="font-family:-apple-system,sans-serif;background:#020617;color:#f8fafc;margin:0;padding:32px;">
<main style="max-width:860px;margin:auto;">
  <h1 style="margin:0 0 6px;">MCP Terminal Agent &amp; Safari Device Auth (RFC 8628)</h1>
  <p style="color:#94a3b8;margin-top:0;">OpenCode-style terminal + browser device activation flow for <strong>Kushagra Gupta</strong>.</p>
  <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px;">
    <button onclick="startFlow()" style="padding:10px 16px;border:none;border-radius:8px;background:#38bdf8;color:#082f49;font-weight:700;cursor:pointer;">1. Start Device Flow</button>
    <a id="verifyLink" href="/device" target="_blank" style="padding:10px 16px;border-radius:8px;background:#22c55e;color:#052e16;font-weight:700;text-decoration:none;">2. Open Verification Page</a>
    <button onclick="pollToken()" style="padding:10px 16px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:#f8fafc;cursor:pointer;">3. Poll /oauth/token</button>
  </div>
  <pre id="out" style="background:#0f172a;padding:16px;border-radius:10px;border:1px solid #1e293b;overflow:auto;white-space:pre-wrap;word-break:break-word;font-size:13px;">Click "1. Start Device Flow" to generate a device code...</pre>
</main>
<script>
let lastDeviceCode = '';
async function startFlow(){
  const body = new URLSearchParams({client_id:'kushagra-ai-cli',scope:'read:projects run:agents eval:write',account_name:'Kushagra Gupta'});
  const r = await fetch('/oauth/device/code',{method:'POST',body});
  const data = await r.json();
  lastDeviceCode = data.device_code;
  verifyLink.href = '/device?user_code=' + encodeURIComponent(data.user_code);
  out.textContent = JSON.stringify(data, null, 2);
}
async function pollToken(){
  const body = new URLSearchParams({grant_type:'urn:ietf:params:oauth:grant-type:device_code',device_code:lastDeviceCode,client_id:'kushagra-ai-cli'});
  const r = await fetch('/oauth/token',{method:'POST',body});
  out.textContent = JSON.stringify(await r.json(), null, 2);
}
const demoMode = new URLSearchParams(location.search).get('demo');
if (demoMode === '1') startFlow();
</script></body></html>"""
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/mcp/tools")
    def list_mcp_tools() -> dict[str, object]:
        from mcp_server import ScopedMCPServer

        settings = Settings.from_env()
        server = ScopedMCPServer(workspace_root=Path.cwd(), auth_store=AuthStore(settings.auth_file))
        return {"tools": server.list_tools()}

    @app.post("/mcp/call")
    def call_mcp_tool(req: MCPInvokeRequest) -> dict[str, object]:
        from mcp_server import ScopedMCPServer

        settings = Settings.from_env()
        server = ScopedMCPServer(workspace_root=Path.cwd(), auth_store=AuthStore(settings.auth_file))
        try:
            return {"result": server.call_tool(req.tool_name, req.arguments)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/oauth/device/code")
    async def issue_device_code(request: Request) -> dict[str, object]:
        params = await _read_params(request)
        client_id = params.get("client_id", "kushagra-ai-cli")
        scope = params.get("scope", "read:projects run:agents eval:write")
        account_name = params.get("account_name", default_account)
        device_code = secrets.token_urlsafe(32)
        user_code = _generate_user_code()
        expires_in = 600
        interval = 1

        session = PendingDeviceSession(
            device_code=device_code,
            user_code=user_code,
            client_id=client_id,
            scope=scope,
            account_name=account_name,
            expires_at=time.time() + expires_in,
            interval=interval,
        )
        sessions_by_device_code[device_code] = session
        device_code_by_user_code[user_code.upper()] = device_code

        base_url = str(request.base_url).rstrip("/")
        verification_uri = f"{base_url}/device"
        return {
            "device_code": device_code,
            "user_code": user_code,
            "verification_uri": verification_uri,
            "verification_uri_complete": f"{verification_uri}?user_code={user_code}",
            "expires_in": expires_in,
            "interval": interval,
        }

    @app.get("/device", response_class=HTMLResponse)
    def device_page(user_code: str = "") -> HTMLResponse:
        normalized = user_code.strip().upper()
        device_code = device_code_by_user_code.get(normalized)
        session = sessions_by_device_code.get(device_code) if device_code else None
        account = session.account_name if session else default_account
        scope = session.scope if session else "read:projects run:agents eval:write"
        return HTMLResponse(_render_safari_page(user_code=normalized, account_name=account, scope=scope))

    @app.post("/device/verify", response_class=HTMLResponse)
    async def verify_device(request: Request) -> HTMLResponse:
        params = await _read_params(request)
        user_code = params.get("user_code", "")
        account_name = params.get("account_name", default_account)
        decision = params.get("decision", "approve")
        normalized = user_code.strip().upper()
        device_code = device_code_by_user_code.get(normalized)
        session = sessions_by_device_code.get(device_code) if device_code else None

        if session is None:
            return HTMLResponse(
                _render_safari_page(
                    user_code=normalized,
                    account_name=account_name,
                    scope="read:projects run:agents eval:write",
                    message=f"Unknown or expired device code: {normalized}",
                    state="error",
                ),
                status_code=404,
            )

        if time.time() > session.expires_at:
            return HTMLResponse(
                _render_safari_page(
                    user_code=normalized,
                    account_name=account_name,
                    scope=session.scope,
                    message="This device code has expired. Re-run auth login in your terminal.",
                    state="error",
                ),
                status_code=400,
            )

        session.account_name = account_name.strip() or session.account_name
        if decision == "deny":
            session.status = "denied"
            return HTMLResponse(
                _render_safari_page(
                    user_code=normalized,
                    account_name=session.account_name,
                    scope=session.scope,
                    message="Device authorization denied.",
                    state="denied",
                )
            )

        session.status = "approved"
        session.access_token = f"kushagra_dev_{secrets.token_urlsafe(24)}"
        return HTMLResponse(
            _render_safari_page(
                user_code=normalized,
                account_name=session.account_name,
                scope=session.scope,
                message=f"Authorized {normalized} for {session.account_name}.",
                state="approved",
            )
        )

    @app.post("/oauth/token")
    async def exchange_token(request: Request) -> JSONResponse:
        params = await _read_params(request)
        grant_type = params.get("grant_type", "")
        device_code = params.get("device_code", "")
        client_id = params.get("client_id", "kushagra-ai-cli")
        if grant_type != "urn:ietf:params:oauth:grant-type:device_code":
            return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)

        session = sessions_by_device_code.get(device_code)
        if session is None or session.client_id != client_id:
            return JSONResponse({"error": "invalid_grant"}, status_code=400)

        if time.time() > session.expires_at:
            return JSONResponse({"error": "expired_token"}, status_code=400)

        if session.status == "denied":
            return JSONResponse({"error": "access_denied"}, status_code=400)

        if session.status != "approved" or not session.access_token:
            return JSONResponse({"error": "authorization_pending"}, status_code=400)

        return JSONResponse(
            {
                "access_token": session.access_token,
                "token_type": "Bearer",
                "scope": session.scope,
                "expires_in": 86400,
                "account_name": session.account_name,
            }
        )

    app.state.sessions_by_device_code = sessions_by_device_code
    app.state.device_code_by_user_code = device_code_by_user_code
    return app
