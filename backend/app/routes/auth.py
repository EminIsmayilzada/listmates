"""Google sign-in, the signed-in user, and logout (issue #1).

The browser flow: the frontend links to /auth/google/login -> Google's consent screen ->
/auth/google/callback sets the login cookie -> back to FRONTEND_URL. The two Google endpoints
answer with redirects, not JSON, because a browser opens them. A failed sign-in goes to
FRONTEND_URL/login?error=<reason> so the login page can explain it.
"""
import logging
import secrets

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app import google_oauth, store
from app.auth import get_current_user
from app.config import settings
from app.envelope import google_not_configured, invalid_token, success
from app.sessions import SESSION_COOKIE, SESSION_MAX_AGE, create_session_token

logger = logging.getLogger("listmates")

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# A random value we send to Google and expect back, so nobody can start a sign-in for someone else.
STATE_COOKIE = "listmates_oauth_state"
STATE_COOKIE_PATH = "/api/v1/auth/google"
STATE_MAX_AGE = 10 * 60  # seconds to finish the Google screen


def cookie_secure() -> bool:
    """Secure (sent over HTTPS only) for both cookies in production, where the site is served over
    HTTPS (k8s/app/ingress.yaml). Not in development: http://localhost would never get them back.
    Read on every request, so the tests can switch APP_ENV."""
    return settings.APP_ENV == "production"


def _frontend(path: str) -> str:
    return settings.FRONTEND_URL.rstrip("/") + path


def _login_failed(reason: str) -> RedirectResponse:
    response = RedirectResponse(_frontend(f"/login?error={reason}"), status_code=302)
    response.delete_cookie(STATE_COOKIE, path=STATE_COOKIE_PATH, secure=cookie_secure())
    return response


def _same_state(sent: str | None, expected: str | None) -> bool:
    if not sent or not expected:
        return False
    return secrets.compare_digest(sent.encode(), expected.encode())


@router.get("/google/login", status_code=302, summary="Start Google sign-in (opens Google's consent screen)")
async def google_login():
    if not google_oauth.is_configured():
        raise google_not_configured()
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(google_oauth.build_login_url(state), status_code=302)
    response.set_cookie(STATE_COOKIE, state, max_age=STATE_MAX_AGE, path=STATE_COOKIE_PATH,
                        httponly=True, samesite="lax", secure=cookie_secure())
    return response


@router.get("/google/callback", status_code=302, summary="Google sends the browser back here after sign-in")
async def google_callback(request: Request, code: str | None = None, state: str | None = None,
                          error: str | None = None):
    if error:  # e.g. the user clicked Cancel on Google's screen
        return _login_failed("access_denied" if error == "access_denied" else "google_error")
    if not code or not _same_state(state, request.cookies.get(STATE_COOKIE)):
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
    user = await store.save_google_user(
        google_sub=profile["sub"],
        email=email,
        name=profile.get("name") or email.split("@")[0],
        avatar_url=profile.get("picture"),
        refresh_token=tokens.get("refresh_token"),
    )

    response = RedirectResponse(_frontend("/"), status_code=302)
    response.set_cookie(SESSION_COOKIE, create_session_token(user["id"]), max_age=SESSION_MAX_AGE,
                        path="/", httponly=True, samesite="lax", secure=cookie_secure())
    response.delete_cookie(STATE_COOKIE, path=STATE_COOKIE_PATH, secure=cookie_secure())
    return response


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
