"""Calls to Google APIs (Calendar, Gmail) as a signed-in user, with httpx2.

    response = await google_api.request(user_id, "POST", url, json={...})

When the user connects Google Calendar in Settings (app/routes/auth.py), Google gives us a long-lived
refresh token, saved as User.googleRefreshToken. get_access_token() swaps it at Google's token endpoint for a short-lived
access token and keeps that in memory until 60 seconds before it expires.

Every error is a GoogleApiError; two kinds mean "this user can't be served right now":
- GoogleNotConnected: no refresh token (the user never connected Calendar, or disconnected it), or
  (GoogleNotConfigured) Google is not set up on this server.
- GoogleReconnectNeeded: Google refused the refresh token (invalid_grant: revoked, expired or the
  password changed). The user gets googleReconnectNeeded=true and must connect Calendar again. This is the
  user's state, not a failure of ours, so it is not counted in app/metrics.py.
Any other refresh problem records "google_refresh_failed". Messages and logs never contain tokens.

The tests replace _make_client, so they never call Google.
"""
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import NoReturn

import httpx2

from app import metrics, store
from app.config import settings
from app.google_oauth import TOKEN_URL

logger = logging.getLogger("listmates")

REVOKE_URL = "https://oauth2.googleapis.com/revoke"
CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

TIMEOUT_SECONDS = 10
EXPIRY_MARGIN_SECONDS = 60  # use a new access token this long before the old one expires
DEFAULT_EXPIRES_IN = 3600  # Google's usual lifetime, if its answer leaves expires_in out


class GoogleApiError(Exception):
    """A Google call failed. `status` is Google's HTTP status, if it answered. No tokens in the message."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class GoogleNotConnected(GoogleApiError):
    """The user has no Google refresh token, or Google is not set up on this server."""


class GoogleNotConfigured(GoogleNotConnected):
    """GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET is missing: nobody's Google can be used here."""


class GoogleReconnectNeeded(GoogleApiError):
    """Google refused the user's refresh token; they have to connect Google Calendar again."""


@dataclass(frozen=True)
class _CachedToken:
    access_token: str
    expires_at: float  # time.monotonic() after which it is not used any more


_cache: dict[str, _CachedToken] = {}


def _make_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=TIMEOUT_SECONDS)


def clear_cache() -> None:
    """Forget every access token. Used by the tests."""
    _cache.clear()


def forget_access_token(cache_key: str) -> None:
    """Drop a cached access token (a user ID, or the key of a token that belongs to no user)."""
    _cache.pop(cache_key, None)


async def get_access_token(user_id: str, now: float | None = None) -> str:
    """A working access token for the user, from the cache or from a refresh. `now` is for tests."""
    now = time.monotonic() if now is None else now
    cached = _cached(user_id, now)
    if cached is not None:
        return cached

    account = await store.get_google_account(user_id)
    if account is None or not account["refreshToken"]:
        raise GoogleNotConnected("The user has not connected Google")
    if account["reconnectNeeded"]:  # already refused once; don't ask Google again until they reconnect
        raise GoogleReconnectNeeded("The user must connect Google Calendar again")
    _check_configured()
    try:
        return await _fresh_token(user_id, account["refreshToken"], now)
    except GoogleReconnectNeeded:
        await store.set_google_reconnect_needed(user_id, account["refreshToken"])
        raise


async def token_from_refresh_token(cache_key: str, refresh_token: str, now: float | None = None) -> str:
    """Like get_access_token, for a refresh token that belongs to no user: the Gmail sender
    (app/gmail.py). Same cache and errors, but an invalid_grant changes no user."""
    now = time.monotonic() if now is None else now
    cached = _cached(cache_key, now)
    if cached is not None:
        return cached
    _check_configured()
    return await _fresh_token(cache_key, refresh_token, now)


def _cached(cache_key: str, now: float) -> str | None:
    cached = _cache.get(cache_key)
    return cached.access_token if cached is not None and now < cached.expires_at else None


def _check_configured() -> None:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise GoogleNotConfigured("Google is not set up on this server")


async def _fresh_token(cache_key: str, refresh_token: str, now: float) -> str:
    access_token, expires_in = await _refresh(refresh_token)
    _cache[cache_key] = _CachedToken(access_token, now + max(expires_in - EXPIRY_MARGIN_SECONDS, 0))
    return access_token


async def _refresh(refresh_token: str) -> tuple[str, int]:
    """(access token, seconds it lasts) from Google's token endpoint. GoogleReconnectNeeded for
    invalid_grant (not counted); any other problem records "google_refresh_failed"."""
    data = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    try:
        async with _make_client() as client:
            response = await client.post(TOKEN_URL, data=data)
    except httpx2.HTTPError as exc:
        _refresh_failed(f"Could not reach Google: {type(exc).__name__}")

    if response.status_code != 200:
        reason = _error_reason(response)
        if reason == "invalid_grant":
            raise GoogleReconnectNeeded("Google refused the refresh token (invalid_grant)", response.status_code)
        _refresh_failed(f"Google refused the token refresh ({response.status_code}, {reason})", response.status_code)

    try:
        body = response.json()
        access_token = body["access_token"]
        expires_in = int(body.get("expires_in", DEFAULT_EXPIRES_IN))
    except (ValueError, KeyError, TypeError, AttributeError):
        _refresh_failed("Google's answer had no access token")
    if not isinstance(access_token, str) or not access_token:
        _refresh_failed("Google's answer had no access token")
    return access_token, expires_in


def _refresh_failed(message: str, status: int | None = None) -> NoReturn:
    metrics.record("google_refresh_failed")
    raise GoogleApiError(message, status) from None


async def revoke(token: str) -> bool:
    """Ask Google to revoke a refresh token (Disconnect, or a token from the wrong account). Best
    effort: False if Google refused or could not be reached; only the error type is logged."""
    try:
        async with _make_client() as client:
            response = await client.post(REVOKE_URL, data={"token": token})
    except httpx2.HTTPError as exc:
        logger.warning("Revoking a Google token failed (%s)", type(exc).__name__)
        return False
    if response.status_code != 200:
        logger.warning("Google refused to revoke a token (%s, %s)", response.status_code, _error_reason(response))
        return False
    return True


async def request(user_id: str, method: str, url: str, json: dict | None = None) -> httpx2.Response:
    """Call a Google API as the user and return its 2xx response.

    Raises GoogleApiError (with .status when Google answered) for anything else. A 401 means the
    cached access token stopped working early: it is dropped and the call is tried once more.
    """
    return await _request(lambda: get_access_token(user_id), user_id, method, url, json)


async def request_with_refresh_token(cache_key: str, refresh_token: str, method: str, url: str,
                                     json: dict | None = None) -> httpx2.Response:
    """Like request(), with a refresh token that belongs to no user (the Gmail sender)."""
    return await _request(lambda: token_from_refresh_token(cache_key, refresh_token), cache_key, method, url, json)


async def _request(get_token: Callable[[], Awaitable[str]], cache_key: str, method: str, url: str,
                   json: dict | None) -> httpx2.Response:
    for attempt in (1, 2):
        access_token = await get_token()
        try:
            async with _make_client() as client:
                response = await client.request(method, url, json=json,
                                                 headers={"Authorization": f"Bearer {access_token}"})
        except httpx2.HTTPError as exc:
            raise GoogleApiError(f"Could not reach Google: {type(exc).__name__}") from None
        if response.status_code == 401 and attempt == 1:
            forget_access_token(cache_key)
            continue
        if response.status_code >= 400:
            raise GoogleApiError(f"Google answered {response.status_code} ({_error_reason(response)})",
                                 response.status_code)
        return response
    raise AssertionError("unreachable")  # the loop always returns or raises


def _error_reason(response: httpx2.Response) -> str:
    """Google's short error code only, never its full message or our request.

    The token endpoint answers {"error": "invalid_grant", ...}; the APIs answer
    {"error": {"code": 404, "status": "NOT_FOUND", "errors": [{"reason": "notFound"}], ...}}.
    """
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return "unknown"
    if isinstance(error, str):
        return error
    if isinstance(error, dict):
        return str(error.get("status") or error.get("code") or "unknown")
    return "unknown"
