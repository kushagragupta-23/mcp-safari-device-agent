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
        return HTMLResponse("""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MCP Agent &amp; Safari Device Auth · 3D Biometric Vault</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
  <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
  <style>
    :root {
      --bg: #030712;
      --card-bg: rgba(15, 23, 42, 0.78);
      --card-border: rgba(99, 102, 241, 0.25);
      --card-border-glow: rgba(99, 102, 241, 0.55);
      --primary: #818cf8;
      --primary-glow: rgba(129, 140, 248, 0.4);
      --accent: #38bdf8;
      --success: #10b981;
      --text: #f8fafc;
      --text-muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Plus Jakarta Sans', -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      overflow-x: hidden;
      min-height: 100vh;
      position: relative;
    }
    #bg-canvas {
      position: fixed;
      top: 0;
      left: 0;
      width: 100vw;
      height: 100vh;
      z-index: 0;
      pointer-events: none;
    }
    .app-container {
      position: relative;
      z-index: 10;
      max-width: 1100px;
      margin: 0 auto;
      padding: 40px 24px;
    }
    .glass-card {
      background: var(--card-bg);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid var(--card-border);
      border-radius: 20px;
      padding: 32px;
      box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.8), 0 0 25px rgba(99, 102, 241, 0.12);
      transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s, border-color 0.25s;
      transform-style: preserve-3d;
      margin-bottom: 24px;
    }
    .glass-card:hover {
      border-color: var(--card-border-glow);
      box-shadow: 0 30px 60px -12px rgba(0, 0, 0, 0.9), 0 0 35px var(--primary-glow);
    }
    .badge-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 6px 14px;
      border-radius: 9999px;
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      background: rgba(99, 102, 241, 0.12);
      border: 1px solid rgba(99, 102, 241, 0.35);
      color: var(--primary);
      margin-bottom: 16px;
    }
    .pulse-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--primary);
      box-shadow: 0 0 10px var(--primary);
      animation: pulse 2s infinite;
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.4; transform: scale(0.85); }
    }
    h1 {
      font-size: 32px;
      font-weight: 800;
      letter-spacing: -0.02em;
      background: linear-gradient(135deg, #ffffff 0%, #c7d2fe 50%, #818cf8 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      margin-bottom: 8px;
    }
    .subtitle {
      color: var(--text-muted);
      font-size: 15px;
      line-height: 1.6;
      margin-bottom: 24px;
    }
    .metrics-hud {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .metric-pill {
      background: rgba(3, 7, 18, 0.6);
      border: 1px solid rgba(148, 163, 184, 0.15);
      border-radius: 14px;
      padding: 14px 18px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .metric-pill .label { font-size: 12px; color: var(--text-muted); text-transform: uppercase; font-weight: 600; letter-spacing: 0.05em; }
    .metric-pill .value { font-size: 20px; font-weight: 800; color: #f8fafc; font-family: 'JetBrains Mono', monospace; }
    .metric-pill .value.indigo { color: var(--primary); }
    .metric-pill .value.cyan { color: var(--accent); }
    .metric-pill .value.green { color: var(--success); }
    .presets-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 20px;
    }
    .btn {
      padding: 11px 20px;
      border-radius: 12px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.2s;
      border: none;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .btn:hover { transform: translateY(-2px); filter: brightness(1.15); }
    .btn-indigo { background: linear-gradient(135deg, #6366f1 0%, #4338ca 100%); color: #ffffff; }
    .btn-cyan { background: #0284c7; color: #ffffff; }
    .btn-green { background: #10b981; color: #064e3b; }
    .btn-gray { background: #1e293b; color: #f8fafc; border: 1px solid rgba(148,163,184,0.3); }
    .result-display {
      background: rgba(3, 7, 18, 0.88);
      border: 1px solid rgba(99, 102, 241, 0.25);
      border-radius: 14px;
      padding: 22px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 13px;
      line-height: 1.6;
      color: #e2e8f0;
      white-space: pre-wrap;
      word-break: break-word;
      max-height: 400px;
      overflow-y: auto;
    }
    .footer-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 16px;
      border-top: 1px solid rgba(148, 163, 184, 0.15);
      font-size: 13px;
      color: var(--text-muted);
    }
    .footer-bar a { color: var(--primary); text-decoration: none; font-weight: 600; }
    .footer-bar a:hover { text-decoration: underline; }
  </style>
</head>
<body>
  <canvas id="bg-canvas"></canvas>

  <div class="app-container">
    <div class="glass-card">
      <div class="badge-pill">
        <span class="pulse-dot"></span>
        Model Context Protocol (MCP) · RFC 8628 OAuth 2.0 · macOS Safari Bridge
      </div>
      <h1>MCP Terminal Agent &amp; Safari Device Auth</h1>
      <p class="subtitle">
        OpenCode-style terminal &amp; browser OAuth 2.0 Device Authorization Grant with scope gating and MCP tool dispatching.
      </p>

      <div class="metrics-hud">
        <div class="metric-pill">
          <span class="label">OAuth Flow</span>
          <span class="value indigo">RFC 8628 Grant</span>
        </div>
        <div class="metric-pill">
          <span class="label">Browser Target</span>
          <span class="value cyan">macOS Safari</span>
        </div>
        <div class="metric-pill">
          <span class="label">Credential Security</span>
          <span class="value green">chmod 0600</span>
        </div>
        <div class="metric-pill">
          <span class="label">Active MCP Tools</span>
          <span class="value indigo" id="tools-count">5 Tools</span>
        </div>
      </div>

      <div class="presets-bar">
        <button class="btn btn-indigo" onclick="startFlow()">🔐 1. Start Device Flow</button>
        <a id="verifyLink" class="btn btn-green" href="/device" target="_blank">🧭 2. Open Safari Verification</a>
        <button class="btn btn-gray" onclick="pollToken()">🔄 3. Poll /oauth/token</button>
        <button class="btn btn-cyan" onclick="listTools()">🛠️ 4. List MCP Tools</button>
        <button class="btn btn-gray" onclick="runDiagnostics()">🔍 5. Run Repo Diagnostics</button>
      </div>

      <div id="out" class="result-display">🔐 Click "1. Start Device Flow" to generate a one-time user code and initiate Safari authorization...</div>

      <div class="footer-bar" style="margin-top: 24px;">
        <span>Portfolio Project by <strong>Kushagra Gupta</strong></span>
        <span>
          <a href="/docs" target="_blank">OpenAPI Swagger</a> · 
          <a href="https://github.com/kushagragupta-23/mcp-safari-device-agent" target="_blank">GitHub</a>
        </span>
      </div>
    </div>
  </div>

  <script>
    // --- Interactive Logic (Registered Immediately) ---
    window.lastDeviceCode = '';

    window.startFlow = async function() {
      const out = document.getElementById('out');
      const verifyLink = document.getElementById('verifyLink');
      if (!out) return;
      out.textContent = '⏳ Requesting RFC 8628 device authorization code...';
      try {
        const body = new URLSearchParams({client_id: 'kushagra-ai-cli', scope: 'read:projects run:agents eval:write', account_name: 'Kushagra Gupta'});
        const r = await fetch('/oauth/device/code', {method: 'POST', body});
        const data = await r.json();
        window.lastDeviceCode = data.device_code;
        if (verifyLink) verifyLink.href = '/device?user_code=' + encodeURIComponent(data.user_code);
        const lines = [
          '🔑 RFC 8628 DEVICE CODE ISSUED:',
          JSON.stringify(data, null, 2)
        ];
        out.textContent = lines.join('\\n');
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    window.pollToken = async function() {
      const out = document.getElementById('out');
      if (!out) return;
      if (!window.lastDeviceCode) {
        out.textContent = '⚠️ Please click "1. Start Device Flow" first!';
        return;
      }
      out.textContent = '⏳ Polling /oauth/token for user authorization...';
      try {
        const body = new URLSearchParams({grant_type: 'urn:ietf:params:oauth:grant-type:device_code', device_code: window.lastDeviceCode, client_id: 'kushagra-ai-cli'});
        const r = await fetch('/oauth/token', {method: 'POST', body});
        const data = await r.json();
        const lines = [
          '🎫 TOKEN RESPONSE:',
          JSON.stringify(data, null, 2)
        ];
        out.textContent = lines.join('\\n');
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    window.listTools = async function() {
      const out = document.getElementById('out');
      if (!out) return;
      out.textContent = '⏳ Querying MCP server tool registry...';
      try {
        const r = await fetch('/mcp/tools');
        const data = await r.json();
        const lines = [
          '🛠️ REGISTERED MCP TOOLS (MODEL CONTEXT PROTOCOL):',
          JSON.stringify(data, null, 2)
        ];
        out.textContent = lines.join('\\n');
        const countEl = document.getElementById('tools-count');
        if (data.tools && countEl) countEl.textContent = data.tools.length + ' Tools Active';
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    window.runDiagnostics = async function() {
      const out = document.getElementById('out');
      if (!out) return;
      out.textContent = '⏳ Dispatching run_repo_diagnostics tool via MCP protocol...';
      try {
        const r = await fetch('/mcp/call', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({tool_name: 'run_repo_diagnostics', arguments: {}})
        });
        const data = await r.json();
        const lines = [
          '🔍 REPO HEALTH DIAGNOSTICS RESULT:',
          JSON.stringify(data, null, 2)
        ];
        out.textContent = lines.join('\\n');
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    // --- 3D Three.js Interactive Biometric Vault (Safe Fallback) ---
    (function init3D() {
      try {
        if (typeof THREE === 'undefined') return;
        const canvas = document.getElementById('bg-canvas');
        if (!canvas) return;
        const renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true });
        renderer.setSize(window.innerWidth, window.innerHeight);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 1000);
        camera.position.z = 28;

        const gyroGeo1 = new THREE.TorusGeometry(14, 0.12, 16, 100);
        const gyroMat1 = new THREE.MeshBasicMaterial({ color: 0x818cf8, wireframe: true, transparent: true, opacity: 0.35 });
        const gyro1 = new THREE.Mesh(gyroGeo1, gyroMat1);
        scene.add(gyro1);

        const gyroGeo2 = new THREE.TorusGeometry(10, 0.1, 16, 80);
        const gyroMat2 = new THREE.MeshBasicMaterial({ color: 0x38bdf8, wireframe: true, transparent: true, opacity: 0.4 });
        const gyro2 = new THREE.Mesh(gyroGeo2, gyroMat2);
        gyro2.rotation.x = Math.PI / 2;
        scene.add(gyro2);

        const octGeo = new THREE.OctahedronGeometry(6, 1);
        const octMat = new THREE.MeshBasicMaterial({ color: 0x6366f1, wireframe: true, transparent: true, opacity: 0.3 });
        const oct = new THREE.Mesh(octGeo, octMat);
        scene.add(oct);

        let mouseX = 0, mouseY = 0;
        window.addEventListener('mousemove', function(e) {
          mouseX = (e.clientX - window.innerWidth / 2) * 0.0006;
          mouseY = (e.clientY - window.innerHeight / 2) * 0.0006;
        });

        window.addEventListener('resize', function() {
          camera.aspect = window.innerWidth / window.innerHeight;
          camera.updateProjectionMatrix();
          renderer.setSize(window.innerWidth, window.innerHeight);
        });

        function animate() {
          requestAnimationFrame(animate);
          gyro1.rotation.y += 0.002 + mouseX * 0.04;
          gyro1.rotation.x += 0.001;
          gyro2.rotation.z += 0.003 + mouseY * 0.04;
          oct.rotation.y -= 0.002;
          renderer.render(scene, camera);
        }
        animate();
      } catch (e) {
        console.warn('3D biometric vault canvas fallback active:', e);
      }
    })();
  </script>
</body>
</html>""")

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
