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
        banner_class = "success" if state == "approved" else "error" if state in {"error", "denied"} else "info"
        banner = f'<div class="banner {banner_class}">{safe_msg}</div>'

    if state != "approved":
        actions = f"""
        <form method="post" action="/device/verify" class="form-stack">
          <label>
            <span>Device activation code</span>
            <input class="code-input" name="user_code" value="{safe_code}" required autocomplete="one-time-code" />
          </label>
          <label>
            <span>Account or profile</span>
            <input name="account_name" value="{safe_account}" required autocomplete="username" />
          </label>
          <div class="button-row">
            <button type="submit" name="decision" value="approve" class="approve">Authorize device</button>
            <button type="submit" name="decision" value="deny" class="deny">Deny</button>
          </div>
        </form>
        """
    else:
        actions = """
        <div class="complete-box">
          <div class="complete-icon">✓</div>
          <strong>Device activated</strong>
          <p>Your terminal session is authorized. You can safely return to the CLI.</p>
        </div>
        """

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Authorize Terminal · Kushagra AI</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, sans-serif;
      color: #f8fafc; background:
        radial-gradient(circle at 18% 12%, rgba(129,140,248,.24), transparent 28rem),
        radial-gradient(circle at 82% 8%, rgba(56,189,248,.18), transparent 28rem),
        linear-gradient(135deg,#020617,#0f172a 58%,#020617);
    }}
    main {{ width: min(100%, 470px); border: 1px solid rgba(148,163,184,.22); border-radius: 28px; overflow: hidden;
      background: rgba(15,23,42,.86); box-shadow: 0 30px 100px rgba(0,0,0,.52), inset 0 1px 0 rgba(255,255,255,.04); }}
    .hero {{ padding: 28px 28px 22px; border-bottom: 1px solid rgba(148,163,184,.16); background: linear-gradient(135deg,rgba(99,102,241,.18),rgba(14,165,233,.08)); }}
    .eyebrow {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:18px; color:#a5b4fc; font-size:12px; font-weight:800; letter-spacing:.11em; text-transform:uppercase; }}
    .eyebrow span:last-child {{ color:#67e8f9; letter-spacing:0; text-transform:none; }}
    h1 {{ margin:0; font-size:31px; line-height:1.05; letter-spacing:-.04em; }}
    .hero p {{ margin:12px 0 0; color:#94a3b8; line-height:1.6; font-size:14px; }}
    .content {{ padding:24px 28px 28px; }}
    .scope-box {{ margin-bottom:18px; padding:13px 14px; border:1px solid rgba(148,163,184,.17); border-radius:15px; background:rgba(2,6,23,.5); color:#94a3b8; font-size:12px; line-height:1.5; }}
    .scope-box code {{ color:#e0f2fe; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }}
    .banner {{ margin-bottom:18px; padding:13px 14px; border-radius:15px; font-size:13px; line-height:1.5; border:1px solid; }}
    .banner.success {{ color:#bbf7d0; border-color:rgba(52,211,153,.38); background:rgba(6,78,59,.24); }}
    .banner.error {{ color:#fecdd3; border-color:rgba(251,113,133,.38); background:rgba(127,29,29,.22); }}
    .banner.info {{ color:#bae6fd; border-color:rgba(56,189,248,.34); background:rgba(12,74,110,.22); }}
    .form-stack {{ display:grid; gap:16px; }}
    label span {{ display:block; margin-bottom:8px; color:#94a3b8; font-size:11px; font-weight:800; letter-spacing:.08em; text-transform:uppercase; }}
    input {{ width:100%; border:1px solid rgba(148,163,184,.28); border-radius:14px; outline:none; padding:13px 14px; background:rgba(2,6,23,.72); color:#f8fafc; font-size:15px; }}
    input:focus {{ border-color:#818cf8; box-shadow:0 0 0 4px rgba(129,140,248,.14); }}
    .code-input {{ text-align:center; font-size:24px; font-weight:850; letter-spacing:.16em; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; color:#e0e7ff; }}
    .button-row {{ display:grid; grid-template-columns:1fr auto; gap:10px; margin-top:2px; }}
    button {{ border:0; border-radius:14px; padding:13px 16px; font-weight:850; cursor:pointer; }}
    .approve {{ color:#022c22; background:linear-gradient(135deg,#34d399,#22d3ee); }}
    .deny {{ color:#cbd5e1; background:rgba(30,41,59,.9); border:1px solid rgba(148,163,184,.25); }}
    .complete-box {{ padding:22px; text-align:center; border-radius:20px; border:1px solid rgba(52,211,153,.28); background:rgba(6,78,59,.18); }}
    .complete-icon {{ width:48px; height:48px; display:grid; place-items:center; margin:0 auto 12px; border-radius:50%; background:#34d399; color:#022c22; font-size:25px; font-weight:900; }}
    .complete-box p {{ margin:7px 0 0; color:#a7f3d0; font-size:13px; line-height:1.5; }}
    .security-note {{ margin-top:18px; color:#64748b; font-size:12px; line-height:1.5; text-align:center; }}
  </style>
</head>
<body>
  <main>
    <section class="hero">
      <div class="eyebrow"><span>Safari device activation</span><span>RFC 8628</span></div>
      <h1>Authorize terminal access</h1>
      <p>Review the activation code and grant scoped access to Kushagra Gupta's AI portfolio MCP tools.</p>
    </section>
    <section class="content">
      <div class="scope-box">Requested scopes<br><code>{safe_scope}</code></div>
      {banner}
      {actions}
      <div class="security-note">Credentials are stored locally outside the repository with restrictive user-only permissions.</div>
    </section>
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
        from ui_pages import render_device_auth_page

        return HTMLResponse(render_device_auth_page())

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
