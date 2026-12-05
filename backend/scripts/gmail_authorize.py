"""Get the refresh token of the ONE Gmail account ListMates sends every email from (issue #16).

Run once, from backend/:   python scripts/gmail_authorize.py

1. Your browser opens Google's consent screen. Sign in with the SENDER account (not your own,
   unless you want to send from it) and allow "Send email on your behalf".
2. Google sends the browser back to http://localhost:8765/, where this script is listening.
3. The script prints GMAIL_SENDER_REFRESH_TOKEN. Put it and GMAIL_SENDER_EMAIL (that account's
   address) in backend/.env. It is a secret: never commit it, paste it in chat or log it.

Needs GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env, and REDIRECT_URI below in the OAuth
client's "Authorized redirect URIs" (Google Cloud -> Google Auth Platform -> Clients -> our client).
"""
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx2

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))  # so "app" can be imported when run as a script

from app.config import settings  # noqa: E402
from app.google_oauth import AUTHORIZE_URL, TOKEN_URL  # noqa: E402

PORT = 8765
REDIRECT_URI = f"http://localhost:{PORT}/"
SCOPE = "https://www.googleapis.com/auth/gmail.send"
TIMEOUT_SECONDS = 15


def build_authorize_url(state: str) -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",  # we want a refresh token
        "prompt": "consent",  # always ask, so Google always sends a new refresh token
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def read_callback(path: str, state: str) -> tuple[str | None, str | None]:
    """(code, error) from the path Google sent the browser to. Not our callback -> (None, None)."""
    query = parse_qs(urlparse(path).query)
    if "error" in query:
        return None, query["error"][0]
    if "code" not in query:
        return None, None  # e.g. /favicon.ico
    if query.get("state", [""])[0] != state:
        return None, "state_mismatch"
    return query["code"][0], None


def refresh_token_from(answer: dict) -> str:
    token = answer.get("refresh_token")
    if not token:
        raise SystemExit("Google sent no refresh token. Remove ListMates at https://myaccount.google.com/permissions "
                         "for the sender account, then run this script again.")
    return token


def wait_for_code(state: str) -> str:
    """Listen on localhost:PORT until Google sends the browser back; return the one-time code."""
    result: dict[str, str | None] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, error = read_callback(self.path, state)
            if code is None and error is None:
                self.send_response(404)
                self.end_headers()
                return
            result.update(code=code, error=error)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            message = "Done. You can close this tab and go back to the terminal." if code else f"Failed: {error}"
            self.wfile.write(f"<p style='font-family:sans-serif'>{message}</p>".encode())

        def log_message(self, *args):  # the request line holds the code: keep it out of the terminal
            pass

    with HTTPServer(("localhost", PORT), Handler) as server:
        while not result:
            server.handle_request()
    if result["error"]:
        raise SystemExit(f"Google sign-in failed: {result['error']}")
    return result["code"]


def exchange(code: str) -> dict:
    response = httpx2.post(TOKEN_URL, timeout=TIMEOUT_SECONDS, data={
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    })
    if response.status_code != 200:
        try:
            reason = response.json().get("error", "unknown")
        except ValueError:
            reason = "unknown"
        raise SystemExit(f"Google refused the code ({response.status_code}, {reason}). "
                         f"Is {REDIRECT_URI} in the OAuth client's Authorized redirect URIs?")
    return response.json()


def main() -> None:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise SystemExit("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env first.")
    state = secrets.token_urlsafe(24)
    url = build_authorize_url(state)
    print("Opening Google's consent screen. Sign in with the account ListMates should send emails from.")
    print(f"If no browser opens, open this link yourself:\n\n{url}\n")
    webbrowser.open(url)
    token = refresh_token_from(exchange(wait_for_code(state)))
    print("Add these lines to backend/.env (never commit them or share the token):\n")
    print(f"GMAIL_SENDER_REFRESH_TOKEN={token}")
    print("GMAIL_SENDER_EMAIL=<the address you just signed in with>")


if __name__ == "__main__":
    main()
