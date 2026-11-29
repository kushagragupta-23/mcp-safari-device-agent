"""HF Inference API tool for MCP Safari Device Agent.

Exposes HF model inference as an MCP tool, callable from the Safari agent UI.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def _load_token() -> str | None:
    token = os.getenv("HF_TOKEN")
    if token:
        return token
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("HF_TOKEN="):
                return line.split("=", 1)[1].strip()
    return None


HF_TOKEN = _load_token()
_DEFAULT_MODEL_URL = "https://api-inference.huggingface.co/models/mistralai/Mistral-7B-Instruct-v0.3"


def hf_infer(prompt: str, model_url: str = _DEFAULT_MODEL_URL, max_new_tokens: int = 256) -> dict:
    """MCP-callable tool: runs inference via HF Inference API.

    Returns a dict with 'output', 'model_url', and optionally 'error'.
    """
    if not HF_TOKEN:
        return {"output": f"[echo] {prompt[:200]}", "model_url": model_url, "error": "HF_TOKEN not set"}

    payload = json.dumps({
        "inputs": prompt,
        "parameters": {"max_new_tokens": max_new_tokens, "return_full_text": False},
    }).encode()
    req = urllib.request.Request(
        model_url, data=payload,
        headers={"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            text = result[0].get("generated_text", "") if isinstance(result, list) else str(result)
            return {"output": text.strip(), "model_url": model_url}
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        return {"output": "", "model_url": model_url, "error": f"HTTP {e.code}: {body[:200]}"}
    except Exception as exc:  # noqa: BLE001
        return {"output": "", "model_url": model_url, "error": str(exc)}


# MCP tool descriptor (used by the agent server to register this tool)
MCP_TOOL_SPEC = {
    "name": "hf_infer",
    "description": "Run text generation inference via Hugging Face Inference API.",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Input prompt for the model"},
            "model_url": {"type": "string", "description": "HF Inference API endpoint URL"},
            "max_new_tokens": {"type": "integer", "default": 256},
        },
        "required": ["prompt"],
    },
    "handler": "hf_infer",
}
