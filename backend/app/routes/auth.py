"""Google sign-in, Connect Google Calendar, the signed-in user, and logout (issues #1, #14, #15).

Sign-in: the frontend links to /auth/google/login -> Google (name, email and picture only) ->
/auth/google/callback sets the login cookie -> back to FRONTEND_URL. A failed sign-in goes to
FRONTEND_URL/login?error=<reason> so the login page can explain it.

Connect Google Calendar: Settings links to /auth/google/calendar/connect?next=/settings -> Google
(calendar.events, with a refresh token) -> the same /auth/google/callback, which stores the token and
goes back to FRONTEND_URL<next>?calendar=connected (or denied, wrong_account, failed). Calendar is
asked for separately because it is a sensitive scope: Google shows "Google hasn't verified this app"
for it, and sign-in should not.

The state cookie (signed with JWT_SECRET) says which of the two flows Google is coming back from,
and for a connect: which user started it and where to go back to. The Google endpoints answer with
redirects, not JSON, because a browser opens them.
"""
import logging
import secrets
from datetime import timedelta

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import RedirectResponse

from app import calendar_sync, google_api, google_oauth, store
from app.auth import current_user_or_none, get_current_user
from app.config import settings
from app.envelope import google_not_configured, invalid_token, success
from app.models.base import utcnow
from app.sessions import ALGORITHM, SESSION_COOKIE, SESSION_MAX_AGE, create_session_token
from app.validation import check_next_path

logger = logging.getLogger("listmates")

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# A random value we send to Google and expect back, so nobody can finish a flow someone else started.
STATE_COOKIE = "listmates_oauth_state"
STATE_COOKIE_PATH = "/api/v1/auth/google"
STATE_MAX_AGE = 10 * 60  # seconds to finish the Google screen

LOGIN_FLOW = "login"
CALENDAR_FLOW = "calendar"


def cookie_secure() -> bool:
    """Secure (sent over HTTPS only) for both cookies in production, where the site is served over
    HTTPS (k8s/app/ingress.yaml). Not in development: http://localhost would never get them back.
    Read on every request, so the tests can switch APP_ENV."""
    return settings.APP_ENV == "production"


def _frontend(path: str) -> str:
    return settings.FRONTEND_URL.rstrip("/") + path


def _redirect_clearing_state(url: str) -> RedirectResponse:
    response = RedirectResponse(url, status_code=302)
    response.delete_cookie(STATE_COOKIE, path=STATE_COOKIE_PATH, secure=cookie_secure())
    return response


def _login_failed(reason: str) -> RedirectResponse:
    return _redirect_clearing_state(_frontend(f"/login?error={reason}"))


def _calendar_done(next_path: str, outcome: str) -> RedirectResponse:
    """Back to the page that started Connect Google Calendar, with ?calendar=<outcome>."""
    separator = "&" if "?" in next_path else "?"
    return _redirect_clearing_state(_frontend(f"{next_path}{separator}calendar={outcome}"))


def _same_state(sent: str | None, expected: str | None) -> bool:
    if not sent or not expected:
        return False
    return secrets.compare_digest(sent.encode(), expected.encode())


def _start_flow(google_url_for, flow: dict) -> RedirectResponse:
    """Redirect to Google with a new random state, and remember the state and the flow in the
    signed, short-lived state cookie."""
    state = secrets.token_urlsafe(32)
    now = utcnow()
    cookie = jwt.encode({**flow, "state": state, "iat": now, "exp": now + timedelta(seconds=STATE_MAX_AGE)},
                        settings.JWT_SECRET, algorithm=ALGORITHM)
    response = RedirectResponse(google_url_for(state), status_code=302)
    response.set_cookie(STATE_COOKIE, cookie, max_age=STATE_MAX_AGE, path=STATE_COOKIE_PATH,
                        httponly=True, samesite="lax", secure=cookie_secure())
    return response


def _read_flow(request: Request) -> dict | None:
    """The state cookie's contents, or None if it is missing, expired or was changed."""
    cookie = request.cookies.get(STATE_COOKIE)
    if not cookie or not settings.JWT_SECRET:
        return None
    try:
        flow = jwt.decode(cookie, settings.JWT_SECRET, algorithms=[ALGORITHM],
                          options={"require": ["state", "flow", "exp"]})
    except jwt.InvalidTokenError:
        return None
    if flow["flow"] == CALENDAR_FLOW and not (isinstance(flow.get("uid"), str) and isinstance(flow.get("next"), str)):
        return None
    return flow


@router.get("/google/login", status_code=302, summary="Start Google sign-in (opens Google's sign-in screen)")
async def google_login():
    if not google_oauth.is_configured():
        raise google_not_configured()
    return _start_flow(google_oauth.build_login_url, {"flow": LOGIN_FLOW})


@router.get("/google/calendar/connect", status_code=302,
            summary="Connect Google Calendar (opens Google's consent screen for calendar.events)")
async def google_calendar_connect(next: str | None = None, user: dict = Depends(get_current_user)):
    """`next`: the page to come back to, a path on this site (default /settings). Google then sends
    the browser to `next` with ?calendar=connected, denied, wrong_account or failed."""
    next_path = check_next_path(next)
    if not google_oauth.is_configured():
        raise google_not_configured()
    return _start_flow(lambda state: google_oauth.build_calendar_url(state, user["email"]),
                       {"flow": CALENDAR_FLOW, "uid": user["id"], "next": next_path})


@router.get("/google/callback", status_code=302, summary="Google sends the browser back here")
async def google_callback(request: Request, background: BackgroundTasks, code: str | None = None,
                          state: str | None = None, error: str | None = None):
    flow = _read_flow(request)
    if flow is not None and flow["flow"] == CALENDAR_FLOW:
        return await _finish_calendar_connect(request, background, flow, code, state, error)

    if error:  # e.g. the user clicked Cancel on Google's screen
        return _login_failed("access_denied" if error == "access_denied" else "google_error")
    if not code or not _same_state(state, flow["state"] if flow else None):
        return _login_failed("invalid_state")
    if not google_oauth.is_configured():
        return _login_failed("not_configured")

    try:
        tokens = await google_oauth.exchange_code(code)
        profile = await google_oauth.fetch_profile(tokens["access_token"])
    except google_oauth.GoogleAuthError as exc:
        logger.warning("Google sign-in failed: %s", exc)  # never contains tokens
        return _login_failed("google_failed")
    if profile.get("email_verified") is False:
        return _login_failed("email_not_verified")

    email = profile["email"]
    # Sign-in never stores or clears a refresh token: Calendar has its own connect flow.
    user = await store.save_google_user(
        google_sub=profile["sub"],
        email=email,
        name=profile.get("name") or email.split("@")[0],
        avatar_url=profile.get("picture"),
    )

    response = _redirect_clearing_state(_frontend("/"))
    response.set_cookie(SESSION_COOKIE, create_session_token(user["id"]), max_age=SESSION_MAX_AGE,
                        path="/", httponly=True, samesite="lax", secure=cookie_secure())
    return response


async def _finish_calendar_connect(request: Request, background: BackgroundTasks, flow: dict,
                                   code: str | None, state: str | None, error: str | None) -> RedirectResponse:
    next_path = flow["next"]
    if error:  # Cancel on Google's screen
        return _calendar_done(next_path, "denied" if error == "access_denied" else "failed")
    if not code or not _same_state(state, flow["state"]):
        return _calendar_done(next_path, "failed")
    # The same person must still be signed in here: a connect started by one account can never
    # store a token for another.
    user = await current_user_or_none(request)
    if user is None or user["id"] != flow["uid"]:
        return _calendar_done(next_path, "failed")
    if not google_oauth.is_configured():
        return _calendar_done(next_path, "failed")

    try:
        tokens = await google_oauth.exchange_code(code)
        profile = await google_oauth.fetch_profile(tokens["access_token"])
    except google_oauth.GoogleAuthError as exc:
        logger.warning("Connecting Google Calendar failed: %s", exc)  # never contains tokens
        return _calendar_done(next_path, "failed")

    if profile["sub"] != await store.google_sub_of(user["id"]):
        # Another Google account than the one they sign in with. Its token is dropped, not revoked:
        # that account may be another ListMates user's, and revoking would end their own connection.
        return _calendar_done(next_path, "wrong_account")
    if not google_oauth.granted_calendar(tokens):  # they unticked Calendar
        return _calendar_done(next_path, "denied")
    refresh_token = tokens.get("refresh_token")
    if not refresh_token:  # prompt=consent always gives one; never store half a connection
        logger.warning("Connecting Google Calendar failed: Google sent no refresh token")
        return _calendar_done(next_path, "failed")

    await store.save_calendar_token(user["id"], refresh_token)
    google_api.forget_access_token(user["id"])  # any cached access token belongs to the old grant
    background.add_task(calendar_sync.sync_owner_lists, user["id"])
    return _calendar_done(next_path, "connected")


@router.get("/me", summary="The signed-in user's own account")
async def me(user: dict = Depends(get_current_user)):
    found = await store.get_user(user["id"])
    if found is None:  # the account was deleted after the cookie was made
        raise invalid_token()
    return success(found, "You are signed in.")


@router.post("/logout", summary="Sign out (removes the login cookie)")
async def logout():
    response = success(None, "You are signed out.")
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=cookie_secure())
    return response
