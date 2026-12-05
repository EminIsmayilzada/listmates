"""Response envelope and API errors used by every endpoint.

Success: {"success": true, "message": ..., "data": ..., "meta": ...}
Error:   {"success": false, "error": {"code": ..., "message": ..., "details": [...]}}

The error codes are the ones in docs/API.md, section 6.
"""
from typing import Any

from fastapi.responses import JSONResponse


def success(data: Any, message: str, status_code: int = 200,
            meta: dict | None = None, headers: dict | None = None) -> JSONResponse:
    """Build a success response. `meta` is only added for paged lists."""
    body: dict[str, Any] = {"success": True, "message": message, "data": data}
    if meta is not None:
        body["meta"] = meta
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def error_body(code: str, message: str, details: list | None = None) -> dict:
    """Build the error envelope. `details` is only added for validation errors."""
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"success": False, "error": error}


class ApiError(Exception):
    """Raise this anywhere. The handler in app/handlers.py turns it into the error envelope."""

    def __init__(self, status_code: int, code: str, message: str,
                 details: list | None = None, headers: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


# Shortcuts for each error code in docs/API.md, section 6.

def validation_error(details: list) -> ApiError:
    return ApiError(400, "VALIDATION_ERROR", "The request contains invalid or missing fields.", details)


def invalid_json() -> ApiError:
    return ApiError(400, "INVALID_JSON", "The request body must be a valid JSON object.")


def auth_required() -> ApiError:
    return ApiError(401, "AUTH_REQUIRED",
                    "Sign in first. (In development you can also add the header "
                    "Authorization: Bearer <token>.)",
                    headers={"WWW-Authenticate": "Bearer"})


def invalid_token() -> ApiError:
    return ApiError(401, "INVALID_TOKEN",
                    "The token is missing its Bearer prefix or is not valid.",
                    headers={"WWW-Authenticate": "Bearer"})


def invalid_session() -> ApiError:
    """The login cookie is expired, was changed, or belongs to a deleted account."""
    return ApiError(401, "INVALID_TOKEN",
                    "Your sign-in has expired or is not valid. Please sign in again.",
                    headers={"WWW-Authenticate": "Bearer"})


def forbidden(message: str) -> ApiError:
    return ApiError(403, "FORBIDDEN", message)


def list_not_found(list_id: str) -> ApiError:
    return ApiError(404, "LIST_NOT_FOUND", f"No list with ID {list_id} was found.")


def item_not_found(item_id: str) -> ApiError:
    return ApiError(404, "ITEM_NOT_FOUND", f"No task with ID {item_id} was found in this list.")


def user_not_found(user_id: str) -> ApiError:
    """Also for users who exist but are not visible to the caller (e.g. not followed)."""
    return ApiError(404, "USER_NOT_FOUND", f"No user with ID {user_id} was found.")


def notification_not_found(notification_id: str) -> ApiError:
    """Also for another user's notification: never reveal that it exists."""
    return ApiError(404, "NOTIFICATION_NOT_FOUND", f"No notification with ID {notification_id} was found.")


def report_not_found(month: str) -> ApiError:
    return ApiError(404, "REPORT_NOT_FOUND", f"You have no report for {month}.")


def ai_unavailable() -> ApiError:
    """The AI provider failed or gave an unusable answer (app/ai.py raised AiError)."""
    return ApiError(503, "AI_UNAVAILABLE",
                    "The AI helper isn't available right now. Please try again in a minute.")


def weather_unavailable() -> ApiError:
    """Open-Meteo did not answer, or sent something we could not read (app/weather.py)."""
    return ApiError(503, "WEATHER_UNAVAILABLE", "The weather forecast isn't available right now. Please try again later.")


def google_reconnect_needed() -> ApiError:
    """Google refused the user's stored Calendar token: connect Google Calendar again in Settings."""
    return ApiError(409, "GOOGLE_RECONNECT_NEEDED",
                    "ListMates can't use your Google Calendar right now. Reconnect it in Settings, then retry.")


def calendar_not_connected() -> ApiError:
    """The user never connected Google Calendar (or disconnected it), e.g. when scheduling a meeting."""
    return ApiError(409, "CALENDAR_NOT_CONNECTED", "Connect Google Calendar in Settings to schedule meetings.")


def google_unavailable() -> ApiError:
    """A Google API call failed (or Google is not set up on this server)."""
    return ApiError(503, "GOOGLE_UNAVAILABLE", "Google isn't available right now. Please try again in a minute.")


def email_opted_out() -> ApiError:
    return ApiError(409, "EMAIL_OPTED_OUT",
                    "You turned off emails in Settings. Turn them on to get your report by email.")


def email_unavailable() -> ApiError:
    """Gmail failed, or the sender account is not set up (GMAIL_SENDER_* in backend/.env)."""
    return ApiError(503, "EMAIL_UNAVAILABLE", "Email isn't available right now. Please try again later.")


def google_not_configured() -> ApiError:
    return ApiError(503, "GOOGLE_NOT_CONFIGURED",
                    "Google sign-in is not set up on this server. Fill in the GOOGLE_* and JWT_SECRET "
                    "values in backend/.env.")


def service_unavailable() -> ApiError:
    """GET /health: the database did not answer the ping."""
    return ApiError(503, "SERVICE_UNAVAILABLE", "The database is not reachable.",
                    [{"field": "db", "message": "down"}])


def game_already_finished(game: str = "word") -> ApiError:
    """A move in today's game after it was solved (or, for the word game, ran out of guesses).
    `game` names it in the message: "word" or "Sudoku"."""
    return ApiError(409, "GAME_ALREADY_FINISHED",
                    f"You've already finished today's {game}. Come back tomorrow for a new one.")


def already_played(name: str) -> ApiError:
    """POST /games/remind/{user_id} for someone who has already played today's game."""
    return ApiError(409, "ALREADY_PLAYED", f"{name} has already played today's Daily Word.")


def reminder_already_sent(name: str) -> ApiError:
    """POST /games/remind/{user_id} a second time on the same day."""
    return ApiError(409, "REMINDER_ALREADY_SENT", f"You've already reminded {name} today.")


def public_limit_reached() -> ApiError:
    return ApiError(409, "PUBLIC_LIST_LIMIT_REACHED",
                    "You already have 4 Public lists. Make one of them Network or Personal first.")


def follow_not_found(user_id: str) -> ApiError:
    """DELETE /users/{id}/follow when you neither follow nor asked to follow them."""
    return ApiError(404, "FOLLOW_NOT_FOUND", f"You don't follow user {user_id} and have no request to them.")


def follow_request_not_found(user_id: str) -> ApiError:
    """Accept or decline when user_id has no pending request to you."""
    return ApiError(404, "FOLLOW_REQUEST_NOT_FOUND", f"User {user_id} has no pending follow request to you.")


def cannot_follow_yourself() -> ApiError:
    return ApiError(409, "CANNOT_FOLLOW_YOURSELF", "You can't follow yourself.")


def follow_already_exists(following: bool) -> ApiError:
    """POST /users/{id}/follow when you already follow them or already asked."""
    message = "You already follow this user." if following else "You already asked to follow this user."
    return ApiError(409, "FOLLOW_ALREADY_EXISTS", message)


def comment_not_found(comment_id: str) -> ApiError:
    return ApiError(404, "COMMENT_NOT_FOUND", f"No comment with ID {comment_id} was found on this list.")


def unsupported_file_type() -> ApiError:
    return ApiError(400, "UNSUPPORTED_FILE_TYPE", "Only PNG, JPEG, GIF and WebP images and PDF files can be uploaded.")


def file_too_large() -> ApiError:
    return ApiError(413, "FILE_TOO_LARGE", "Files can be at most 10 MB.")


def file_not_found(file_id: str) -> ApiError:
    return ApiError(404, "FILE_NOT_FOUND", f"No file with ID {file_id} was found.")


def task_not_missed() -> ApiError:
    """A nudge for a task that wasn't missed yesterday or today."""
    return ApiError(409, "TASK_NOT_MISSED", "You can only nudge about a daily task missed yesterday or today.")


def nudge_already_sent() -> ApiError:
    return ApiError(409, "NUDGE_ALREADY_SENT", "You've already nudged about this task today.")


def group_not_found(group_id: str) -> ApiError:
    """Also for a group the caller is not in: never reveal that it exists."""
    return ApiError(404, "GROUP_NOT_FOUND", f"No group with ID {group_id} was found.")
