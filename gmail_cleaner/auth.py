"""Gmail OAuth 2.0 authentication module."""

import json
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from gmail_cleaner.config import GMAIL_SCOPES, CREDENTIALS_PATH, TOKEN_PATH
from gmail_cleaner.ui import console, print_success, print_error, print_info, print_warning


def authenticate():
    """
    Authenticate with Gmail API using OAuth 2.0.

    Returns:
        googleapiclient.discovery.Resource: Authenticated Gmail API service.

    Raises:
        FileNotFoundError: If credentials.json is missing.
        Exception: If authentication fails.
    """
    creds = None

    # Check for credentials file
    if not CREDENTIALS_PATH.exists():
        print_error("credentials.json not found!")
        console.print(
            "\n  [dim]To set up Gmail API access:[/]\n"
            "  1. Go to [link=https://console.cloud.google.com/]Google Cloud Console[/link]\n"
            "  2. Create a project → Enable the [bold]Gmail API[/]\n"
            "  3. Configure OAuth consent screen\n"
            "  4. Create OAuth 2.0 Client ID (Desktop App)\n"
            "  5. Download [bold]credentials.json[/] → place in project root\n"
        )
        raise FileNotFoundError(
            f"Missing credentials file: {CREDENTIALS_PATH}"
        )

    # Load existing token
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(
                str(TOKEN_PATH), GMAIL_SCOPES
            )
        except (json.JSONDecodeError, ValueError):
            print_warning("Corrupted token file, re-authenticating...")
            TOKEN_PATH.unlink(missing_ok=True)
            creds = None

    # Refresh or create new credentials
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print_info("Refreshing access token...")
            try:
                creds.refresh(Request())
                print_success("Token refreshed")
            except Exception:
                print_info("Token refresh failed, re-authenticating...")
                TOKEN_PATH.unlink(missing_ok=True)
                creds = None

        if not creds:
            print_info("Opening browser for Gmail authorization...")
            console.print(
                "  [dim]A browser window will open. Sign in and grant access.[/]"
            )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_PATH), GMAIL_SCOPES
            )
            creds = flow.run_local_server(port=0)
            print_success("Authorization successful!")

        # Save token for future use
        TOKEN_PATH.write_text(creds.to_json())
        print_success(f"Token saved to {TOKEN_PATH.name}")

    # Build Gmail service
    service = build("gmail", "v1", credentials=creds)

    # Verify connection by fetching profile
    try:
        profile = service.users().getProfile(userId="me").execute()
        email = profile.get("emailAddress", "unknown")
        total = profile.get("messagesTotal", 0)
        print_success(f"Connected as [bold]{email}[/]")
        print_info(f"Total messages in account: {total:,}")
    except Exception as e:
        print_error(f"Failed to verify connection: {e}")
        raise

    return service
