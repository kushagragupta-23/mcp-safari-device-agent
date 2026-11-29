---
title: MCP Terminal Agent & Safari Device Auth
emoji: 🔐
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
license: mit
pinned: false
---

# MCP Terminal Agent With OpenCode-Style Safari Device Auth (RFC 8628)

![Overview Banner](assets/overview-banner.png)

Open-source **Model Context Protocol (MCP)** tool server + CLI implementing **OAuth 2.0 Device Authorization Grant (RFC 8628)** modeled after **OpenCode** (`opencode auth login`), launching **macOS Safari** locally and serving an interactive verification UI on Hugging Face Spaces.

---

## Live Demo & Embedded Video

![Live Demo Walkthrough](assets/demo.gif)

<video src="assets/demo.mp4" controls muted playsinline width="100%"></video>

> [Watch / Download Full HD Demo Video (MP4)](assets/demo.mp4)

### Screenshots Gallery
| Device Auth & MCP Playground | RFC 8628 Device Code Issued |
|---|---|
| ![Playground](assets/ss-home.png) | ![Device Code](assets/ss-demo-run.png) |
| **Safari Verification Screen (`/device`)** | **OpenAPI Endpoints (`/docs`)** |
| ![Safari Verify](assets/ss-benchmark.png) | ![OpenAPI](assets/ss-swagger-api.png) |

---

## Architecture & Device Flow

```mermaid
sequenceDiagram
    participant CLI as Terminal CLI (kushagra-ai)
    participant Auth as RFC 8628 Server (/oauth)
    participant Safari as macOS Safari (/device)
    participant MCP as Scoped MCP Server

    CLI->>Auth: POST /oauth/device/code
    Auth-->>CLI: device_code + user_code (KUSH-XXXX)
    CLI->>Safari: open -a Safari /device?user_code=KUSH-XXXX
    CLI->>Auth: Poll POST /oauth/token (authorization_pending)
    Safari->>Auth: User clicks Authorize Device
    Auth-->>CLI: 200 OK (access_token + scopes)
    CLI->>MCP: JSON-RPC tools/call (requires read:projects)
```

## Key Features
- **OpenCode-Style Safari Activation:** Copies `user_code` via `pbcopy`, opens macOS Safari (`open -a Safari`), polls `/oauth/token`, and saves credentials (`0600`) to `~/.local/share/kushagra-ai/auth.json`.
- **Dual Provider Support:** Works out-of-the-box with the built-in RFC 8628 server or real GitHub OAuth Device Flow (`KUSHAGRA_AUTH_PROVIDER=github` + `GITHUB_CLIENT_ID`).
- **Scoped MCP CLI & Stdio Bridge:** `kushagra-ai mcp tools`, `kushagra-ai mcp call <tool>`, `src/mcp_server.py`, and `src/stdio_bridge.py` gate tool calls behind OAuth scopes and block path traversal.
- **Zero Extra Form Dependencies:** Parses RFC 8628 `application/x-www-form-urlencoded` and JSON natively without `python-multipart`.

See [docs/OPENCODE_SAFARI_DEVICE_AUTH.md](docs/OPENCODE_SAFARI_DEVICE_AUTH.md).

## Run Locally, Safari Activation, or Hugging Face Spaces
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v

# Launch macOS Safari Device Activation for Kushagra Gupta
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli auth activate --user "Kushagra Gupta"
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli auth status
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli mcp call list_workspace_files
```
