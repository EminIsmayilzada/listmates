"""Google sign-in and Google Calendar connect (OAuth 2.0 authorization code flow) with httpx2.

1. build_login_url() (sign-in) or build_calendar_url() (connect Calendar, from Settings) sends the
   browser to Google's screen.
2. Google redirects back to GOOGLE_REDIRECT_URI with a one-time ?code=... (both flows share it).
3. exchange_code() swaps the code for tokens; fetch_profile() reads who signed in.

The tests replace exchange_code and fetch_profile, so they never call Google.
"""
from urllib.parse import urlencode

import httpx2

from app.config import settings

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

# Sign-in asks only for basic, non-sensitive scopes, so Google shows no "Google hasn't verified this
# app" page (our app is published but not verified). Calendar (#14, #15) is a sensitive scope: the
# user gives it separately, from Settings (CALENDAR_SCOPES). Users are never asked for Gmail: every
# email (#16) is sent from the app's own sender account, which gives gmail.send once through
# scripts/gmail_authorize.py.
SCOPES = ["openid", "email", "profile"]

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
CALENDAR_SCOPES = ["openid", "email", CALENDAR_SCOPE]  # openid + email: to check it's the same account

TIMEOUT_SECONDS = 10


class GoogleAuthError(Exception):
    """Google refused the code or could not be reached. The message never contains tokens."""


def is_configured() -> bool:
    return all([settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET,
                settings.GOOGLE_REDIRECT_URI, settings.JWT_SECRET])


def build_login_url(state: str) -> str:
    """Sign-in: who you are, no refresh token (a stored Calendar token is never touched)."""
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "prompt": "select_account",  # let people with several Google accounts pick one
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def build_calendar_url(state: str, email: str) -> str:
    """Connect Google Calendar: asks for calendar.events and a refresh token."""
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(CALENDAR_SCOPES),
        "access_type": "offline",  # a refresh token, so we can update the calendar later
        "prompt": "consent",  # always show consent, so Google always sends a new refresh token
        "include_granted_scopes": "true",
        "login_hint": email,  # Google picks the account the user signed in with
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def granted_calendar(tokens: dict) -> bool:
    """Did the user leave the Calendar box ticked? Google lists the granted scopes in `scope`."""
    scope = tokens.get("scope")
    return isinstance(scope, str) and CALENDAR_SCOPE in scope.split()


async def exchange_code(code: str) -> dict:
    """Swap the one-time code for tokens: {access_token, refresh_token?, id_token, ...}."""
    data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    try:
        async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(TOKEN_URL, data=data)
    except httpx2.HTTPError as exc:
        raise GoogleAuthError(f"Could not reach Google: {type(exc).__name__}") from None
    if response.status_code != 200:
        # Google's error code only (e.g. invalid_grant), never the request, which holds the secret
        reason = _error_code(response)
        raise GoogleAuthError(f"Google refused the code ({response.status_code}, {reason})")
    tokens = response.json()
    if "access_token" not in tokens:
        raise GoogleAuthError("Google's answer had no access token")
    return tokens


async def fetch_profile(access_token: str) -> dict:
    """Who signed in: {sub, email, email_verified, name, picture, ...}."""
    try:
        async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
    except httpx2.HTTPError as exc:
        raise GoogleAuthError(f"Could not reach Google: {type(exc).__name__}") from None
    if response.status_code != 200:
        raise GoogleAuthError(f"Google refused the profile request ({response.status_code})")
    profile = response.json()
    if not profile.get("sub") or not profile.get("email"):
        raise GoogleAuthError("Google's profile had no account ID or email")
    return profile


def _error_code(response: httpx2.Response) -> str:
    try:
        return str(response.json().get("error", "unknown"))
    except ValueError:
        return "unknown"
