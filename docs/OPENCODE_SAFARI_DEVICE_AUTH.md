# OpenCode-Style Terminal & Safari Device Authentication (RFC 8628)

This project implements an **OAuth 2.0 Device Authorization Grant (RFC 8628)** flow modeled directly after how **OpenCode** (`opencode auth login` / `/connect`) authenticates users in the terminal via **macOS Safari**.

---

## 1. How OpenCode Does Terminal + Safari Device Activation

1. **Terminal Initiation:** The CLI (`opencode auth login` or `/connect` in the TUI) sends a `POST` request to the provider's device authorization endpoint (e.g., `https://github.com/login/device/code`).
2. **Code & URL Display:** The terminal receives `device_code`, `user_code`, `verification_uri`, `expires_in`, and `interval`, prints the short alphanumeric `user_code`, and launches **Safari** directly to `verification_uri`.
3. **Browser Authorization (Safari):** The user signs in / verifies the `user_code` in Safari and clicks **Authorize**.
4. **Token Polling:** While Safari is open, the terminal polls the token endpoint (`POST /oauth/token` with `grant_type=urn:ietf:params:oauth:grant-type:device_code`). It handles `authorization_pending` and `slow_down` cleanly without crashing.
5. **Local Token Persistence:** Upon approval, the CLI writes the credential bundle (`access_token`, `token_type`, `scope`, `account`, `expires_at`) to `~/.local/share/opencode/auth.json` (in this repo: `~/.local/share/kushagra-ai/auth.json`).

---

## 2. How It Works in This Repository (`KUSHAGRA GUPTA`)

We support **two modes** using the exact same CLI (`kushagra-ai auth login`):

### Mode A: Built-in Local Safari Device Auth Server (Default — Zero External Keys Needed)
Runs a real FastAPI RFC 8628 OAuth 2.0 Device Authorization server on `http://127.0.0.1:8787`:
- `POST /oauth/device/code` -> issues `device_code`, `user_code` (e.g., `KUSH-4829`), `verification_uri`, `verification_uri_complete`
- `GET /device` -> clean Safari-optimized web page branded for **Kushagra Gupta AI Portfolio**, pre-filling `?user_code=...` and showing requested scopes (`read:projects`, `run:agents`, `eval:write`)
- `POST /device/approve` / `POST /device/deny` -> approves or denies the device session
- `POST /oauth/token` -> returns RFC 8628 compliant `authorization_pending`, `access_denied`, `expired_token`, or `200 OK` with `access_token`

### Mode B: Real GitHub OAuth Device Flow in Safari
Set `KUSHAGRA_AUTH_PROVIDER=github` and `GITHUB_CLIENT_ID=<your_github_oauth_app_client_id>` in `.env`. The CLI calls `https://github.com/login/device/code`, opens `https://github.com/login/device` in **Safari**, copies the code to your macOS clipboard (`pbcopy`), polls `https://github.com/login/oauth/access_token`, and persists the token to `~/.local/share/kushagra-ai/auth.json`.

---

## 3. Running Device Activation Right Now on macOS Safari

```bash
# 1. Start the local RFC 8628 Device Auth Server (or run in a separate terminal)
.venv/bin/python -m kushagra_ai.cli auth serve --port 8787

# 2. Trigger OpenCode-style Safari device login
.venv/bin/python -m kushagra_ai.cli auth login --user "Kushagra Gupta"

# Or run the all-in-one command that starts the local server in-process,
# opens Safari to the verification page, waits for your click, and saves auth.json:
.venv/bin/python -m kushagra_ai.cli auth activate --user "Kushagra Gupta"

# 3. Check stored session
.venv/bin/python -m kushagra_ai.cli auth status
```

### Authenticating `opencode` itself (if desired)
If you also want to authenticate the `opencode` binary installed on your Mac:
```bash
opencode auth login
# Select GitHub Copilot or OpenAI -> Safari opens -> paste the code shown in terminal
```
