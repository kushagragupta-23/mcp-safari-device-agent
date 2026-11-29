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

![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![RFC 8628](https://img.shields.io/badge/OAuth%202.0-RFC%208628-blue.svg)
![Tests](https://img.shields.io/badge/Pytest-Passing-brightgreen.svg)
![Hugging Face Spaces](https://img.shields.io/badge/HF%20Spaces-Docker%207860-yellow.svg)

![Overview Banner](assets/overview-banner.png)

> **TL;DR:** An open-source **Model Context Protocol (MCP)** tool server, stdio bridge, and terminal agent implementing **OAuth 2.0 Device Authorization Grant (RFC 8628)** modeled after **OpenCode** (`opencode auth login`)—automatically copying the one-time code, launching **macOS Safari**, polling for approval, storing `0600` credentials in `~/.local/share/kushagra-ai/auth.json`, and enforcing token scopes before every MCP tool call.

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

## Architecture & Device Activation Sequence

```mermaid
sequenceDiagram
    participant CLI as Terminal CLI (kushagra-ai)
    participant Auth as RFC 8628 Server (/oauth)
    participant Safari as macOS Safari (/device)
    participant Store as auth.json (0600)
    participant MCP as Scoped MCP Server

    CLI->>Auth: POST /oauth/device/code
    Auth-->>CLI: device_code + user_code (e.g. 4DV2-8TZJ)
    CLI->>Safari: open -a Safari /device?user_code=4DV2-8TZJ
    CLI->>Auth: Poll POST /oauth/token (authorization_pending)
    Safari->>Auth: User clicks Authorize Device
    Auth-->>CLI: 200 OK (access_token + scopes)
    CLI->>Store: Persist session (~/.local/share/kushagra-ai/auth.json)
    CLI->>MCP: JSON-RPC tools/call (requires read:projects scope)
```

---

## Production Engineering Highlights
- **Zero `python-multipart` Dependency:** Parses RFC 8628 `application/x-www-form-urlencoded` and JSON requests cleanly via stdlib `urllib.parse.parse_qs`.
- **Dual OAuth Providers:** Works locally out-of-the-box with the built-in RFC 8628 server (`provider="local"`) OR with real GitHub OAuth Device Flow (`KUSHAGRA_AUTH_PROVIDER=github` + `GITHUB_CLIENT_ID`).
- **4 Scoped MCP Tools (`src/mcp_server.py`):**
  - `list_workspace_files` (`read:projects`)
  - `read_project_doc` (`read:projects`, path-traversal protected)
  - `check_auth_session` (`read:projects`)
  - `search_workspace` (`read:projects`, safe repo grep capped at 15 matches)
- **Antigravity / IDE Stdio Bridge:** [src/stdio_bridge.py](src/stdio_bridge.py) speaks newline-delimited JSON-RPC 2.0 over stdin/stdout.

See [docs/OPENCODE_SAFARI_DEVICE_AUTH.md](docs/OPENCODE_SAFARI_DEVICE_AUTH.md) for full details.

---

## CLI & API Reference

```bash
# 1. One-command macOS Safari Device Activation
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli auth activate --user "Kushagra Gupta"

# 2. Check active session
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli auth status

# 3. Discover and invoke scoped MCP tools (fails if unauthenticated)
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli mcp tools
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli mcp call list_workspace_files
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli mcp call search_workspace --arg query="RFC 8628"

# 4. Run multi-step terminal agent loop using Safari-authenticated MCP tools
PYTHONPATH=src .venv/bin/python -m kushagra_ai.cli agent run "Inspect RFC 8628 auth implementation"
```

---

## 2-Minute Interview Walkthrough
1. **Context:** *"Terminal AI agents shouldn't ask users to paste raw long-lived API keys into source files or configs."*
2. **Design:** *"I implemented OpenCode-style RFC 8628 Device Authorization Flow that opens macOS Safari automatically, polls `/oauth/token`, persists `0600` credentials outside the repo, and gates every MCP JSON-RPC tool call behind explicit token scopes."*
3. **Impact:** *"Unauthenticated or under-scoped MCP tool calls are rejected immediately, while authorized sessions can run `agent run` and `mcp call` seamlessly."*

---

## Setup & Deployment

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v

# Docker / Hugging Face Docker Space (port 7860)
docker build -t mcp-safari-device-agent .
docker run -p 7860:7860 mcp-safari-device-agent
```

- **Author & License:** Built by **Kushagra Gupta** · MIT License ([LICENSE](LICENSE)).
