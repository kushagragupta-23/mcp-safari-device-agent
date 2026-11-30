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

<div align="center">

# 🔐 MCP Safari Device Agent

### Model Context Protocol tool server with OAuth 2.0 Device Authorization (RFC 8628), macOS Safari auth flow, scope enforcement & HF Inference as an MCP tool

[![CI](https://github.com/kushagragupta-23/mcp-safari-device-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/kushagragupta-23/mcp-safari-device-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3b82f6.svg?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![RFC 8628](https://img.shields.io/badge/OAuth%202.0-RFC%208628%20Device%20Auth-blue.svg?style=for-the-badge)](https://www.rfc-editor.org/rfc/rfc8628)
[![Tests Passing](https://img.shields.io/badge/Tests-1%2F1%20Passing-brightgreen.svg?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
[![HF Spaces](https://img.shields.io/badge/🤗%20Live%20Demo-HF%20Spaces-FFD21E.svg?style=for-the-badge)](https://huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent)

<br/>

### 🟢 [**▶ Try the Live Demo on Hugging Face Spaces**](https://huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent)
> Explore the MCP tool playground, trigger the OAuth device flow, and call HF inference as an MCP tool — all in browser.

![Updated UI console](assets/ui-console.png)

</div>

---

## 🚀 What This Does

A **complete Model Context Protocol (MCP) server** that implements the full **OAuth 2.0 Device Authorization Grant (RFC 8628)** — the same auth pattern used by tools like OpenCode. It automatically copies the device code, opens **macOS Safari**, polls for approval, and then enforces token scopes before allowing any MCP tool call.

```
kushagra_ai auth activate
        │
        ▼
  POST /device/code → code: "DX2K-G35H" (copied to clipboard)
        │
        ▼
  Safari opens → user visits /device?user_code=DX2K-G35H → approves
        │
        ▼
  Token issued → saved to ~/.local/share/kushagra-ai/auth.json (0600)
        │
        ▼
  MCP tools now available (scope-gated per tool)
```

---

## 🤗 Hugging Face Spaces — Live Demo

> **[https://huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent](https://huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent)**

The live demo lets you:
- 🔐 **Walk through the RFC 8628 device auth flow** — see the device code, verification URL, and approval step
- 🛠️ **Browse all MCP tools** via the `/mcp/tools` endpoint — full tool registry with descriptions and schemas
- 🤖 **Call `hf_infer` as an MCP tool** — send prompts to Mistral-7B via the MCP protocol directly from the UI
- 🔍 **Run repo diagnostics** — the `run_repo_diagnostics` tool scans your project and reports health metrics
- 📊 **View the diagnostics dashboard** — `/diagnostics` renders a live HTML report of all tool calls
- 🔑 **Inspect token scope enforcement** — try calling a scoped tool with/without valid credentials

Add your `HF_TOKEN` as a Space secret to enable the `hf_infer` MCP tool for live Mistral inference.

![Live Demo](assets/demo.gif)

---

## ✨ Key Features

| Feature | Detail |
|---------|--------|
| 🔐 **RFC 8628 Device Auth** | Full OAuth 2.0 device authorization grant — CLI + browser flow |
| 🌐 **macOS Safari Integration** | Auto-opens Safari, copies code to clipboard, polls until approved |
| 🗝️ **Scope Enforcement** | Per-tool scope requirements checked on every MCP call |
| 🛠️ **MCP Tool Server** | Full Model Context Protocol server with stdio bridge |
| 🤖 **`hf_infer` MCP Tool** | Mistral-7B inference exposed as a first-class MCP tool |
| 🔍 **Repo Diagnostics Tool** | `run_repo_diagnostics` — health check runner for all 6 AI repos |
| 🔒 **Secure Credential Store** | `auth.json` stored at `chmod 0600`, never committed to git |

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                  MCP Safari Device Agent                      │
│                                                              │
│  CLI: kushagra_ai auth activate --user "Kushagra Gupta"      │
│  ├── POST /device/code → {device_code, user_code, url}       │
│  ├── Copy code to clipboard                                  │
│  ├── open -a Safari <verification_url>                       │
│  └── Poll GET /token until approved (RFC 8628 §3.4)          │
│                                                              │
│  MCP Server (stdio bridge):                                  │
│  ├── GET  /mcp/tools         → list registered tools         │
│  ├── POST /mcp/call          → dispatch tool call            │
│  │   ├── hf_infer()          → Mistral-7B via HF API         │
│  │   └── run_repo_diagnostics() → multi-repo health check    │
│  └── Scope gate: 401 if token missing required scope         │
└──────────────────────────────────────────────────────────────┘
```

---

## ⚡ Quick Start

```bash
git clone https://github.com/kushagragupta-23/mcp-safari-device-agent
cd mcp-safari-device-agent

echo "HF_TOKEN=hf_your_token_here" > .env

pip install -e ".[dev]"

# Start the MCP server
uvicorn src.kushagra_ai.server:app --reload

# In another terminal: authenticate via Safari
PYTHONPATH=src python -m kushagra_ai.cli auth activate --user "Your Name"
```

```bash
# Or with Docker
docker compose up
```

---

## 🧪 CLI Reference

```bash
# Authenticate (opens Safari with device code)
kushagra_ai auth activate --user "Kushagra Gupta"

# Check auth status
kushagra_ai auth status

# List available MCP tools
kushagra_ai tools list

# Call the HF inference tool
kushagra_ai tools call hf_infer --prompt "Explain RAG in one sentence"

# Run repo diagnostics
kushagra_ai tools call run_repo_diagnostics
```

---

## 🧪 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/device/code` | Start device authorization flow |
| `GET` | `/device` | User verification page (opens in Safari) |
| `POST` | `/token` | Poll for access token |
| `GET` | `/mcp/tools` | List all registered MCP tools |
| `POST` | `/mcp/call` | Call an MCP tool |
| `GET` | `/diagnostics` | HTML diagnostics dashboard |
| `GET` | `/docs` | Interactive Swagger UI |

---

## 📁 Project Structure

```
mcp-safari-device-agent/
├── src/kushagra_ai/
│   ├── server.py         # FastAPI MCP server + device auth endpoints
│   ├── cli.py            # CLI: auth activate, tools list/call
│   ├── hf_tool.py        # hf_infer MCP tool (Mistral-7B via HF API)
│   └── auth.json         # 🔒 NOT committed — stored at chmod 0600
├── tests/
│   └── test_mcp.py       # 1 pytest test
├── assets/
├── Dockerfile
└── docker-compose.yml
```

---

## 🎬 Screenshots

| Device Auth & MCP Playground | RFC 8628 Device Code |
|---|---|
| ![Playground](assets/ui-console.png) | ![Device Code](assets/ss-demo-run.png) |
| **Safari Verification Screen** | **OpenAPI Docs** |
| ![Safari](assets/ss-benchmark.png) | ![Swagger](assets/ss-swagger-api.png) |

---


---

## 🧠 Engineering Decisions & Trade-offs (Systems Deep Dive)

| Decision | Chosen Architecture | Alternative Considered | Why & Trade-off |
|---|---|---|---|
| **Authentication** | **OAuth 2.0 Device Auth Grant (RFC 8628)** | Hardcoded API keys in local config files | Raw API keys in configs risk accidental Git commits. Device flow provides short-lived, scope-gated tokens stored securely at `chmod 0600`. |
| **Browser Integration** | **macOS Safari automatic launch** | Headless browser emulation | Opening the native Safari browser allows developers to use existing system sessions, password managers, and Touch ID biometrics. |
| **Tool Execution** | **Model Context Protocol (MCP) tool server** | Custom proprietary RPC format | MCP is the open industry standard for AI tool integration, compatible with Claude Desktop, cursor, and custom LLM agents. |
| **Permission Control** | **Per-tool scope gating** | Unrestricted tool access | Every MCP tool call is checked against token scopes, preventing prompt injection from executing unauthorized workspace modifications. |

---

## 🎯 2-Minute Interview Walkthrough (Show & Tell)

If you are demonstrating this project in an engineering interview, follow this exact 4-step sequence:

1. **Open the Live Demo**: Navigate to [huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent](https://huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent).
2. **Demonstrate Device Flow**: Click "Generate Device Code" → see the user code `DX2K-G35H`, open Safari verification endpoint, and approve the session.
3. **Browse Registered Tools**: Navigate to `/mcp/tools` to show the complete MCP registry with parameter schemas.
4. **Execute Scoped MCP Tool**: Call `run_repo_diagnostics` and `hf_infer` via the MCP protocol interface and inspect the structured JSON-RPC responses.

## 🛠️ Tech Stack

`FastAPI` · `Pydantic` · `OAuth 2.0 RFC 8628` · `MCP Protocol` · `Mistral-7B` · `HF Inference API` · `macOS Safari` · `pytest` · `Docker`

---

## 🔗 Links

| Resource | URL |
|----------|-----|
| 🤗 Live Demo | [huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent](https://huggingface.co/spaces/kushagragupta1998/mcp-safari-device-agent) |
| 📦 GitHub | [github.com/kushagragupta-23/mcp-safari-device-agent](https://github.com/kushagragupta-23/mcp-safari-device-agent) |
| 📖 RFC 8628 | [rfc-editor.org/rfc/rfc8628](https://www.rfc-editor.org/rfc/rfc8628) |
| 🤖 Mistral-7B | [huggingface.co/mistralai/Mistral-7B-Instruct-v0.3](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3) |

---

## 📄 License

MIT © [Kushagra Gupta](https://github.com/kushagragupta-23)

## Open-source portfolio data

Part of Kushagra Gupta's six-repo AI engineering portfolio. Real-world open-source reference data lives at [kushagragupta1998/ai-portfolio-open-data](https://huggingface.co/datasets/kushagragupta1998/ai-portfolio-open-data), sourced from permissive upstream datasets including invoice extraction (CC-BY-4.0), customer-support tickets (MIT), and rag-mini-wikipedia (CC-BY-3.0).

### Sibling projects
- [Rag Assistant Golden Dataset](https://github.com/kushagragupta-23/rag-assistant-golden-dataset)
- [Guardrailed Support Agent](https://github.com/kushagragupta-23/guardrailed-support-agent)
- [Ai Automation Triage Workflow](https://github.com/kushagragupta-23/ai-automation-triage-workflow)
- [Document Extraction Pipeline](https://github.com/kushagragupta-23/document-extraction-pipeline)
- [Llm Eval Monitoring Dashboard](https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard)
- [Mcp Safari Device Agent](https://github.com/kushagragupta-23/mcp-safari-device-agent)
