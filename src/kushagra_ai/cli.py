"""Unified CLI for OpenCode-style Safari Device Auth and all 6 AI Engineering projects."""

from __future__ import annotations

import threading
import time

import click
import uvicorn

from kushagra_ai.config import Settings
from kushagra_ai.device_auth.client import DeviceAuthClient
from kushagra_ai.device_auth.server import create_device_auth_app
from kushagra_ai.device_auth.store import AuthStore


@click.group()
def main() -> None:
    """Kushagra Gupta AI Engineering Portfolio CLI."""


@main.group()
def auth() -> None:
    """OpenCode-style terminal + Safari OAuth device authentication commands."""


@auth.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8787, show_default=True, type=int)
@click.option("--user", "account_name", default="Kushagra Gupta", show_default=True)
def auth_serve(host: str, port: int, account_name: str) -> None:
    """Run the RFC 8628 OAuth Device Authorization server for Safari login."""
    app = create_device_auth_app(default_account=account_name)
    uvicorn.run(app, host=host, port=port, log_level="info")


@auth.command("login")
@click.option("--user", "account_name", default="Kushagra Gupta", show_default=True)
@click.option("--provider", default=None, help="Override KUSHAGRA_AUTH_PROVIDER (local|github)")
@click.option("--no-browser", is_flag=True, help="Print verification URL without opening Safari")
@click.option("--timeout", default=180.0, show_default=True, type=float)
def auth_login(account_name: str, provider: str | None, no_browser: bool, timeout: float) -> None:
    """Authenticate terminal session via Safari (like `opencode auth login`)."""
    settings = Settings.from_env()
    chosen_provider = provider or settings.auth_provider
    store = AuthStore(settings.auth_file)
    client = DeviceAuthClient(
        store=store,
        provider=chosen_provider,
        base_url=settings.auth_server_url,
        github_client_id=settings.github_client_id,
    )
    try:
        client.authenticate(
            account_name=account_name,
            open_browser=(not no_browser) and settings.auto_open_safari,
            timeout_seconds=timeout,
            printer=click.echo,
        )
    finally:
        client.close()


@auth.command("activate")
@click.option("--user", "account_name", default="Kushagra Gupta", show_default=True)
@click.option("--port", default=8787, show_default=True, type=int)
@click.option("--timeout", default=180.0, show_default=True, type=float)
def auth_activate(account_name: str, port: int, timeout: float) -> None:
    """One-command Safari activation: starts local RFC 8628 server, opens Safari, saves auth.json."""
    settings = Settings.from_env()
    app = create_device_auth_app(default_account=account_name)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)

    store = AuthStore(settings.auth_file)
    client = DeviceAuthClient(
        store=store,
        provider="local",
        base_url=f"http://127.0.0.1:{port}",
    )
    try:
        client.authenticate(
            account_name=account_name,
            open_browser=True,
            timeout_seconds=timeout,
            printer=click.echo,
        )
    finally:
        client.close()
        server.should_exit = True
        thread.join(timeout=2.0)


@auth.command("status")
def auth_status() -> None:
    """Show stored device authentication sessions."""
    settings = Settings.from_env()
    store = AuthStore(settings.auth_file)
    sessions = store.load_all()
    if not sessions:
        click.echo(f"No active device sessions in {settings.auth_file}. Run `kushagra-ai auth activate`.")
        return
    for provider, session in sessions.items():
        masked = session.access_token[:14] + "..." if len(session.access_token) > 14 else "***"
        click.echo(
            f"[{provider}] account={session.account_name} token={masked} "
            f"scopes={','.join(session.scopes)} device={session.device_label}"
        )


@auth.command("logout")
@click.option("--provider", default=None, help="Specific provider to remove (default: all)")
def auth_logout(provider: str | None) -> None:
    """Remove stored device authentication credentials."""
    settings = Settings.from_env()
    store = AuthStore(settings.auth_file)
    removed = store.delete(provider=provider)
    click.echo("Logged out." if removed else "No matching session found.")


@main.group()
def mcp() -> None:
    """Invoke scoped MCP tools authenticated by Safari Device Auth."""


@mcp.command("tools")
def mcp_tools() -> None:
    """List available scoped MCP tools."""
    import json
    from pathlib import Path
    from mcp_server import ScopedMCPServer

    settings = Settings.from_env()
    server = ScopedMCPServer(workspace_root=Path.cwd(), auth_store=AuthStore(settings.auth_file))
    click.echo(json.dumps(server.list_tools(), indent=2))


@mcp.command("call")
@click.argument("tool_name")
@click.option("--arg", "raw_args", multiple=True, help="key=value argument pairs")
def mcp_call(tool_name: str, raw_args: tuple[str, ...]) -> None:
    """Call an MCP tool using the stored Safari Device Auth session."""
    import json
    from pathlib import Path
    from mcp_server import ScopedMCPServer

    parsed_args = {}
    for pair in raw_args:
        if "=" in pair:
            k, v = pair.split("=", 1)
            parsed_args[k] = v

    settings = Settings.from_env()
    server = ScopedMCPServer(workspace_root=Path.cwd(), auth_store=AuthStore(settings.auth_file))
    result = server.call_tool(tool_name=tool_name, arguments=parsed_args)
    click.echo(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
