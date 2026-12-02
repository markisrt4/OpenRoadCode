# SPDX-License-Identifier: MIT
"""Register Google and Microsoft calendar accounts using a local browser."""

from __future__ import annotations

import argparse
import re
import webbrowser
from datetime import datetime, timedelta, timezone
from getpass import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import monotonic

from security.environment_variable_secret_manager import EnvironmentVariableSecretManager

from .calendar_accounts import CalendarAccount, load_accounts, save_accounts
from .calendar_provider_factory import CalendarAccountPaths, create_calendar_provider
from .oauth_accounts import SETTINGS
from .oauth_authorization import begin_authorization


def main() -> None:
    """Authorize and validate a new account before persisting credentials."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=tuple(SETTINGS))
    parser.add_argument("--port", type=int, default=8768)
    parser.add_argument(
        "--accounts-file",
        type=Path,
        default=Path.home() / ".config/openroadcode/calendar-accounts.json",
    )
    args = parser.parse_args()
    accounts = load_accounts(args.accounts_file)
    name = input("Calendar account name: ").strip()
    account_id = re.sub(r"[^a-z0-9_]+", "_", f"{args.provider}_{name.lower()}")[:64]
    account = CalendarAccount(account_id, args.provider, name, "oauth")
    if any(item.account_id == account_id for item in accounts):
        parser.error("Account already exists")
    client_id = input("OAuth application client ID: ").strip()
    client_secret = getpass("OAuth client secret (blank if not required): ").strip()
    if not client_id:
        parser.error("Client ID is required")
    settings = SETTINGS[args.provider]
    callback: str | None = None

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            nonlocal callback
            if self.path.startswith("/callback?"):
                callback = f"http://127.0.0.1:{args.port}{self.path}"
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"Authorization received. Return to the terminal.")
            else:
                self.send_error(404)

        def log_message(self, format: str, *args: object) -> None:
            """Suppress callback URLs containing authorization codes."""

    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.timeout = 1
        authorization = begin_authorization(
            settings.authorization,
            client_id,
            f"http://127.0.0.1:{args.port}/callback",
            settings.scope,
            extra={"access_type": "offline", "prompt": "consent"}
            if args.provider == "google"
            else None,
        )
        print("Opening authorization in your browser.")
        if not webbrowser.open(authorization.url):
            print(authorization.url)
        deadline = monotonic() + 300
        while callback is None and monotonic() < deadline:
            server.handle_request()
    if callback is None:
        parser.error("Authorization timed out")
    token = authorization.exchange(callback, settings.token, client_secret or None)
    if not token.refresh_token:
        parser.error("Authorization did not return a refresh token")
    prefix = f"CALENDAR_{account_id.upper()}_"
    credentials = {
        prefix + "CLIENT_ID": client_id,
        prefix + "REFRESH_TOKEN": token.refresh_token,
    }
    if client_secret:
        credentials[prefix + "CLIENT_SECRET"] = client_secret
    paths = CalendarAccountPaths(args.accounts_file.parent / "calendar-accounts", account)
    paths.catalog.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    provider = create_calendar_provider(
        account,
        paths,
        EnvironmentVariableSecretManager(environment=credentials),
        save_secret=credentials.__setitem__,
    )
    now = datetime.now(timezone.utc)
    provider.list_events(now, now + timedelta(days=1))
    if not any(status.ok for status in provider.last_sync_status):
        parser.error("No calendar could be read")
    secrets = EnvironmentVariableSecretManager()
    for key, value in credentials.items():
        secrets.set_secret(key, value)
    save_accounts(args.accounts_file, (*accounts, account))
    print("Account saved. Restart the calendar synchronization service.")


if __name__ == "__main__":
    main()
