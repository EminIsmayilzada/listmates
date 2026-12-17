"""Validation rules for list requests (docs/API.md, section 3).

Every check collects all problems first, then raises one VALIDATION_ERROR,
so the client can mark every wrong field at once.
"""
import json
import re
from datetime import date, datetime
from urllib.parse import urlparse

from app.config import TIMEZONE
from app.envelope import invalid_json, validation_error
from app.games import words

VISIBILITIES = ("personal", "network", "public", "group")
VISIBILITY_MESSAGE = "Visibility must be personal, network, public or group."
LIST_ID_PATTERN = re.compile(r"^list_[0-9]+$")
GROUP_ID_PATTERN = re.compile(r"[0-9a-f]{24}")
ITEM_ID_PATTERN = re.compile(r"item_[0-9]+")
USER_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")  # "user-a", "admin", "user_<hex>"


def check_list_id(list_id: str) -> None:
    if not LIST_ID_PATTERN.match(list_id):
        raise validation_error([{"field": "id", "message": "List IDs look like list_101."}])


def check_item_id(item_id: str) -> None:
    if not ITEM_ID_PATTERN.fullmatch(item_id):
        raise validation_error([{"field": "itemId", "message": "Item IDs look like item_1001."}])


def parse_json_object(raw: bytes) -> dict:
    """Turn the raw request body into a dict, or raise INVALID_JSON."""
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise invalid_json() from None
    if not isinstance(body, dict):
        raise invalid_json()
    return body


GUESS_LENGTH_MESSAGE = "Guesses are 5 letters."
GUESS_UNKNOWN_MESSAGE = "Not in the word list."
GUESS_PATTERN = re.compile(r"[a-z]{5}")


def check_guess_body(body: dict) -> str:
    """The body of POST /games/word/guess: exactly {"guess": "crane"}. Returns the guess,
    stripped and lowercased."""
    details = [{"field": name, "message": "Unknown field."} for name in body if name != "guess"]
    guess = body.get("guess")
    guess = guess.strip().lower() if isinstance(guess, str) else ""
    if not GUESS_PATTERN.fullmatch(guess):
        details.append({"field": "guess", "message": GUESS_LENGTH_MESSAGE})
    elif not words.is_allowed(guess):
        details.append({"field": "guess", "message": GUESS_UNKNOWN_MESSAGE})
    if details:
        raise validation_error(details)
    return guess


GRID_MESSAGE = "grid must be 81 whole numbers from 0 to 9 (0 = empty), row by row."


def check_sudoku_body(body: dict) -> list[int]:
    """The body of POST /games/sudoku/check: exactly {"grid": [81 ints 0-9]}. Returns the grid.
    (Whether the given numbers were kept is checked by the route, which knows the puzzle.)"""
    details = [{"field": name, "message": "Unknown field."} for name in body if name != "grid"]
    grid = body.get("grid")
    # type() rather than isinstance: true and false are ints in Python, but not Sudoku numbers.
    if not (isinstance(grid, list) and len(grid) == 81
            and all(type(value) is int and 0 <= value <= 9 for value in grid)):
        details.append({"field": "grid", "message": GRID_MESSAGE})
    if details:
        raise validation_error(details)
    return grid


def _whole_number(value: str | None, default: int) -> int | None:
    if value is None:
        return default
    return int(value) if re.fullmatch(r"[0-9]+", value) else None


def check_page_query(page: str | None, per_page: str | None, default_per_page: int = 10) -> tuple[int, int]:
    """Check ?page= and ?perPage= (1-50). Returns (page, perPage)."""
    details = []
    page_number = _whole_number(page, default=1)
    if page_number is None or page_number < 1:
        details.append({"field": "page", "message": "Page must be a whole number of 1 or more."})
    per_page_number = _whole_number(per_page, default=default_per_page)
    if per_page_number is None or not 1 <= per_page_number <= 50:
        details.append({"field": "perPage", "message": "perPage must be between 1 and 50."})
    if details:
        raise validation_error(details)
    return page_number, per_page_number


NOTIFICATION_ID_PATTERN = re.compile(r"[0-9a-f]{24}")


def check_notification_id(notification_id: str) -> None:
    if not NOTIFICATION_ID_PATTERN.fullmatch(notification_id):
        raise validation_error([{"field": "id",
                                 "message": "Notification IDs are 24 hexadecimal characters."}])


def check_list_query(page: str | None, per_page: str | None,
                     visibility: str | None) -> tuple[int, int, str | None]:
    """Check the query parameters of GET /lists. Returns (page, perPage, visibility)."""
    details = []
    page_number = _whole_number(page, default=1)
    if page_number is None or page_number < 1:
        details.append({"field": "page", "message": "Page must be a whole number of 1 or more."})
    per_page_number = _whole_number(per_page, default=10)
    if per_page_number is None or not 1 <= per_page_number <= 50:
        details.append({"field": "perPage", "message": "perPage must be between 1 and 50."})
    if visibility is not None and visibility not in VISIBILITIES:
        details.append({"field": "visibility", "message": VISIBILITY_MESSAGE})
    if details:
        raise validation_error(details)
    return page_number, per_page_number, visibility


def check_order_body(body: dict, field: str, current_ids: list[str]) -> list[str]:
    """Check an order body: `field` must hold every ID in current_ids exactly once, and nothing else.

    An ID of someone else's list gets the same message as one that does not exist.
    """
    details = [{"field": name, "message": "Unknown field."} for name in body if name != field]
    ids = body.get(field)
    if not isinstance(ids, list) or not all(isinstance(value, str) for value in ids):
        details.append({"field": field, "message": f"{field} is required and must be an array of IDs."})
    elif len(ids) != len(current_ids) or set(ids) != set(current_ids):
        details.append({"field": field,
                        "message": f"{field} must contain each of the current IDs exactly once and no others."})
    if details:
        raise validation_error(details)
    return ids


READ_ONLY_FIELDS = ("id", "ownerId", "createdAt", "updatedAt")
LIST_FIELDS = ("title", "description", "visibility", "groupId", "items", "notes")
MAX_NOTES_BYTES = 100_000  # the notes as JSON; images are files (GridFS), not part of this


def check_notes(notes, details: list) -> list[dict] | None:
    """Notes are a BlockNote document: an array of block objects, at most MAX_NOTES_BYTES as JSON.

    Adds problems to `details`; returns the notes when they are valid.
    """
    if not isinstance(notes, list) or not all(isinstance(block, dict) for block in notes):
        details.append({"field": "notes", "message": "notes must be an array of editor blocks."})
        return None
    if len(json.dumps(notes, ensure_ascii=False).encode()) > MAX_NOTES_BYTES:
        details.append({"field": "notes", "message": "The notes are too long (at most 100 KB)."})
        return None
    return notes


def check_notes_body(body: dict) -> list[dict]:
    """The body of PUT /lists/{id}/notes: exactly {"notes": [...]}."""
    details = [{"field": name, "message": "Unknown field."} for name in body if name != "notes"]
    notes = None
    if "notes" not in body:
        details.append({"field": "notes", "message": "notes is required."})
    else:
        notes = check_notes(body["notes"], details)
    if details:
        raise validation_error(details)
    return notes
ITEM_FIELDS = ("id", "text", "done", "dueDate", "repeatDaily", "assignees")  # id is optional: see app/store.py
MAX_ASSIGNEES = 20
# Fields the API shows but clients cannot change. They may be sent back (e.g. an item copied
# from a GET) and are ignored; the server keeps its own value.
READ_ONLY_ITEM_FIELDS = ("missedOn", "canNudge")
MAX_ITEMS = 50
DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _is_real_date(value) -> bool:
    if not isinstance(value, str) or not DATE_PATTERN.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _check_item(item, prefix: str, details: list) -> dict | None:
    """Check one task in `items`. Adds problems to `details`; returns the clean item."""
    if not isinstance(item, dict):
        details.append({"field": prefix, "message": "Each item must be an object with a text field."})
        return None
    problems_before = len(details)

    item_id = item.get("id")
    if item_id is not None and not (isinstance(item_id, str) and ITEM_ID_PATTERN.fullmatch(item_id)):
        details.append({"field": f"{prefix}.id", "message": "Item IDs look like item_1001."})
    text = item.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 120:
        details.append({"field": f"{prefix}.text", "message": "Item text must contain 1 to 120 characters."})
    done = item.get("done", False)
    if type(done) is not bool:
        details.append({"field": f"{prefix}.done", "message": "done must be true or false."})
    due_date = item.get("dueDate")
    if due_date is not None and not _is_real_date(due_date):
        details.append({"field": f"{prefix}.dueDate",
                        "message": "dueDate must be a real date in YYYY-MM-DD format."})
    repeat_daily = item.get("repeatDaily", False)
    if type(repeat_daily) is not bool:
        details.append({"field": f"{prefix}.repeatDaily", "message": "repeatDaily must be true or false."})
    # Group lists only (checked in check_list_body); members of the group (checked by the route).
    # Left out: an existing item keeps its assignees.
    assignees = item.get("assignees")
    if assignees is not None:
        if not isinstance(assignees, list) or not all(isinstance(value, str) and USER_ID_PATTERN.fullmatch(value)
                                                      for value in assignees):
            details.append({"field": f"{prefix}.assignees", "message": "assignees must be an array of user IDs."})
        elif len(set(assignees)) > MAX_ASSIGNEES:
            details.append({"field": f"{prefix}.assignees",
                            "message": f"A task can have at most {MAX_ASSIGNEES} assignees."})
        else:
            assignees = list(dict.fromkeys(assignees))
    for field in item:
        if field not in ITEM_FIELDS and field not in READ_ONLY_ITEM_FIELDS:
            details.append({"field": f"{prefix}.{field}", "message": "Unknown field."})

    if len(details) > problems_before:
        return None
    return {"id": item_id, "text": text.strip(), "done": done, "dueDate": due_date, "repeatDaily": repeat_daily,
            "assignees": assignees}


def check_list_body(body: dict, replacing: bool) -> dict:
    """Check a POST body (replacing=False) or a PUT body (replacing=True).

    Returns clean fields (title, description, visibility, groupId, items),
    or raises VALIDATION_ERROR listing every problem.
    """
    details: list[dict] = []

    title = body.get("title")
    if not isinstance(title, str) or len(title.strip()) < 3:
        details.append({"field": "title", "message": "Title is required and must contain at least 3 characters."})
    elif len(title.strip()) > 60:
        details.append({"field": "title", "message": "Title must be at most 60 characters."})

    description = body.get("description")
    if description is None:
        description = ""
    if not isinstance(description, str) or len(description.strip()) > 300:
        details.append({"field": "description", "message": "Description must be text of at most 300 characters."})

    if "visibility" in body:
        visibility = body["visibility"]
        if visibility not in VISIBILITIES:
            details.append({"field": "visibility", "message": VISIBILITY_MESSAGE})
    elif replacing:
        visibility = None
        details.append({"field": "visibility", "message": "Visibility is required when replacing a list."})
    else:
        visibility = "personal"

    group_id = body.get("groupId")
    if visibility == "group":
        if not isinstance(group_id, str) or not GROUP_ID_PATTERN.fullmatch(group_id):
            details.append({"field": "groupId", "message": "A group list needs the groupId of one of your groups."})
    elif group_id is not None:
        details.append({"field": "groupId", "message": "groupId is only allowed when visibility is group."})

    for field in body:
        if field in READ_ONLY_FIELDS:
            details.append({"field": field, "message": "This field is set by the server."})
        elif field not in LIST_FIELDS:
            details.append({"field": field, "message": "Unknown field."})

    items = body.get("items")
    if items is None:
        items = []
    clean_items = []
    if not isinstance(items, list):
        details.append({"field": "items", "message": "items must be an array of items."})
    elif len(items) > MAX_ITEMS:
        details.append({"field": "items", "message": f"A list can have at most {MAX_ITEMS} items."})
    else:
        for index, item in enumerate(items):
            clean = _check_item(item, f"items[{index}]", details)
            if clean is not None:
                clean_items.append(clean)

    if visibility != "group":
        details += [{"field": f"items[{index}].assignees", "message": "Only tasks in group lists can be assigned."}
                    for index, item in enumerate(items if isinstance(items, list) else [])
                    if isinstance(item, dict) and item.get("assignees")]

    # Optional. Left out of a PUT, the list keeps its notes (None means "unchanged").
    notes = check_notes(body["notes"], details) if "notes" in body else None

    if details:
        raise validation_error(details)
    return {"title": title.strip(), "description": description.strip(),
            "visibility": visibility, "groupId": group_id, "items": clean_items, "notes": notes}


# --- Users and profiles --------------------------------------------------------



def check_user_id(user_id: str, field: str = "id") -> None:
    if not USER_ID_PATTERN.fullmatch(user_id):
        raise validation_error([{"field": field, "message": "User IDs look like user-a or user_<24 hex>."}])


MAX_SEARCH_LENGTH = 50


def check_search_query(search: str | None) -> str:
    """?search= of GET /users: 1-50 characters after trimming. Returns it trimmed."""
    text = (search or "").strip()
    if not 1 <= len(text) <= MAX_SEARCH_LENGTH:
        raise validation_error([{"field": "search",
                                 "message": f"search must contain 1 to {MAX_SEARCH_LENGTH} characters."}])
    return text


PROFILE_FIELDS = ("bio", "socialLinks", "emailOptOut")
SOCIAL_LINK_KEYS = ("instagram", "tiktok", "facebook", "website")
MAX_BIO_LENGTH = 160
MAX_URL_LENGTH = 300


def is_https_url(value) -> bool:
    if not isinstance(value, str) or len(value) > MAX_URL_LENGTH or any(ch.isspace() for ch in value):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def check_profile_body(body: dict) -> dict:
    """The body of PATCH /me: any of bio (max 160), socialLinks and emailOptOut.

    socialLinks replaces all the links: an object with instagram, tiktok, facebook and/or website,
    each an https URL; an empty string or null removes that link. Returns only the fields sent.
    """
    details = [{"field": name, "message": "Unknown field."} for name in body if name not in PROFILE_FIELDS]
    fields: dict = {}
    if not any(name in body for name in PROFILE_FIELDS):
        details.append({"field": "body", "message": "Send at least one of bio, socialLinks or emailOptOut."})

    if "bio" in body:
        bio = body["bio"] if body["bio"] is not None else ""
        if not isinstance(bio, str) or len(bio.strip()) > MAX_BIO_LENGTH:
            details.append({"field": "bio", "message": f"bio must be text of at most {MAX_BIO_LENGTH} characters."})
        else:
            fields["bio"] = bio.strip()

    if "socialLinks" in body:
        links = body["socialLinks"] if body["socialLinks"] is not None else {}
        if not isinstance(links, dict):
            details.append({"field": "socialLinks", "message": "socialLinks must be an object."})
        else:
            clean = {}
            for key, value in links.items():
                if key not in SOCIAL_LINK_KEYS:
                    details.append({"field": f"socialLinks.{key}",
                                    "message": "Links can be instagram, tiktok, facebook or website."})
                elif value is None or value == "":
                    continue
                elif not is_https_url(value):
                    details.append({"field": f"socialLinks.{key}", "message": "Links must be https:// URLs."})
                else:
                    clean[key] = value
            fields["socialLinks"] = clean

    if "emailOptOut" in body:
        if type(body["emailOptOut"]) is not bool:
            details.append({"field": "emailOptOut", "message": "emailOptOut must be true or false."})
        else:
            fields["emailOptOut"] = body["emailOptOut"]

    if details:
        raise validation_error(details)
    return fields


# --- Comments ------------------------------------------------------------------

OBJECT_ID_PATTERN = re.compile(r"[0-9a-f]{24}")
MAX_COMMENT_LENGTH = 500


def check_object_id(value: str, field: str, name: str) -> None:
    """IDs made by MongoDB (comments, groups, files): 24 hexadecimal characters."""
    if not OBJECT_ID_PATTERN.fullmatch(value):
        raise validation_error([{"field": field, "message": f"{name} IDs are 24 hexadecimal characters."}])


def check_comment_body(body: dict) -> dict:
    """The body of POST /lists/{id}/comments: {"text": 1-500 characters, "itemId"?: a task of the list}.
    Returns {text (trimmed), itemId (or None)}."""
    details = [{"field": name, "message": "Unknown field."} for name in body if name not in ("text", "itemId")]
    text = body.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= MAX_COMMENT_LENGTH:
        details.append({"field": "text", "message": f"Comments must contain 1 to {MAX_COMMENT_LENGTH} characters."})
    item_id = body.get("itemId")
    if item_id is not None and not (isinstance(item_id, str) and ITEM_ID_PATTERN.fullmatch(item_id)):
        details.append({"field": "itemId", "message": "Item IDs look like item_1001."})
    if details:
        raise validation_error(details)
    return {"text": text.strip(), "itemId": item_id}


# --- Reactions -----------------------------------------------------------------

# Lists get cheering reactions; tasks get a mix of cheering and friendly teasing (a task can be
# reacted to before it's done). Task reactions saved with an emoji that is no longer in the set
# stay in the database but are left out of the counts.
LIST_REACTION_EMOJIS = ("👍", "❤️", "🔥", "👏", "😂", "💪")
TASK_REACTION_EMOJIS = ("🔥", "👏", "💪", "👀", "🐌", "💀")
# Sent with a nudge about a missed daily task: friendly mocking.
NUDGE_EMOJIS = ("💀", "🪦", "🫵", "🐌", "😶‍🌫️", "🤮")
# The same emoji sent without its variation selector (U+FE0F) is still that emoji.
EMOJI_ALIASES = {"❤": "❤️", "😶‍🌫": "😶‍🌫️"}


def check_emoji(emoji: str, on_task: bool = False) -> str:
    """One of the reaction emojis for a list, or for a task when on_task. Returns its stored form."""
    emoji = EMOJI_ALIASES.get(emoji, emoji)
    allowed, target = (TASK_REACTION_EMOJIS, "tasks") if on_task else (LIST_REACTION_EMOJIS, "lists")
    if emoji not in allowed:
        raise validation_error([{"field": "emoji",
                                 "message": f"Reactions on {target} can be " + " ".join(allowed) + "."}])
    return emoji


def check_nudge_body(raw: bytes) -> str | None:
    """The optional nudge body {"emoji": one of NUDGE_EMOJIS}. No body means a nudge with no emoji."""
    if not raw.strip():
        return None
    body = parse_json_object(raw)
    details = [{"field": name, "message": "Unknown field."} for name in body if name != "emoji"]
    emoji = body.get("emoji")
    if isinstance(emoji, str):
        emoji = EMOJI_ALIASES.get(emoji, emoji)
    if emoji is not None and emoji not in NUDGE_EMOJIS:
        details.append({"field": "emoji", "message": "Nudges can be " + " ".join(NUDGE_EMOJIS) + "."})
    if details:
        raise validation_error(details)
    return emoji


def check_item_query(item_id: str | None) -> None:
    """?itemId= is optional; when sent it must look like item_1001."""
    if item_id is not None and not ITEM_ID_PATTERN.fullmatch(item_id):
        raise validation_error([{"field": "itemId", "message": "Item IDs look like item_1001."}])


# --- Groups --------------------------------------------------------------------

MAX_GROUP_NAME = 60
MAX_GROUP_MEMBERS = 50


def _group_name(body: dict, details: list) -> str | None:
    name = body.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= MAX_GROUP_NAME:
        details.append({"field": "name", "message": f"Group names have 1 to {MAX_GROUP_NAME} characters."})
        return None
    return name.strip()


def _user_id_list(body: dict, field: str, details: list) -> list[str]:
    """A list of user IDs without repeats, in the order sent. Adds problems to details."""
    ids = body.get(field, [])
    if not isinstance(ids, list) or not all(isinstance(value, str) and USER_ID_PATTERN.fullmatch(value)
                                            for value in ids):
        details.append({"field": field, "message": f"{field} must be an array of user IDs."})
        return []
    if len(ids) > MAX_GROUP_MEMBERS:
        details.append({"field": field, "message": f"A group can have at most {MAX_GROUP_MEMBERS} members."})
        return []
    return list(dict.fromkeys(ids))


def check_group_body(body: dict) -> dict:
    """POST /groups: {name, memberIds}. Returns {name, memberIds}. Whether the members follow the
    leader is checked by the route, which can ask the database."""
    details = [{"field": key, "message": "Unknown field."} for key in body if key not in ("name", "memberIds")]
    name = _group_name(body, details)
    member_ids = _user_id_list(body, "memberIds", details)
    if details:
        raise validation_error(details)
    return {"name": name, "memberIds": member_ids}


def check_group_patch_body(body: dict) -> dict:
    """PATCH /groups/{id}: any of name, addMemberIds and removeMemberIds.
    Returns {name (or None), addMemberIds, removeMemberIds}."""
    allowed = ("name", "addMemberIds", "removeMemberIds")
    details = [{"field": key, "message": "Unknown field."} for key in body if key not in allowed]
    if not any(key in body for key in allowed):
        details.append({"field": "body", "message": "Send name, addMemberIds or removeMemberIds."})
    name = _group_name(body, details) if "name" in body else None
    add_ids = _user_id_list(body, "addMemberIds", details)
    remove_ids = _user_id_list(body, "removeMemberIds", details)
    if details:
        raise validation_error(details)
    return {"name": name, "addMemberIds": add_ids, "removeMemberIds": remove_ids}


MEETING_FIELDS = ("title", "start", "durationMinutes")
MIN_MEETING_TITLE, MAX_MEETING_TITLE = 3, 80
MIN_MEETING_MINUTES, MAX_MEETING_MINUTES = 15, 240
MEETING_START_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}$")


def _meeting_start(value, now: datetime, details: list) -> datetime | None:
    """"YYYY-MM-DDTHH:MM" in Baku time, as an aware datetime; it must be in the future."""
    moment = None
    if isinstance(value, str) and MEETING_START_PATTERN.match(value):
        try:
            moment = datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=TIMEZONE)
        except ValueError:
            pass  # e.g. 2026-02-30T10:00 or 25:00
    if moment is None:
        details.append({"field": "start", "message": "start must be a Baku date and time like 2026-12-20T15:00."})
    elif moment <= now:
        details.append({"field": "start", "message": "start must be in the future."})
        return None
    return moment


def check_meeting_body(body: dict, now: datetime | None = None) -> dict:
    """POST /groups/{id}/meetings: {title (3-80), start ("YYYY-MM-DDTHH:MM", Baku, future),
    durationMinutes (15-240)}. Returns {title (trimmed), start (aware datetime), durationMinutes}."""
    now = datetime.now(TIMEZONE) if now is None else now
    details = [{"field": key, "message": "Unknown field."} for key in body if key not in MEETING_FIELDS]

    title = body.get("title")
    if not isinstance(title, str) or not MIN_MEETING_TITLE <= len(title.strip()) <= MAX_MEETING_TITLE:
        details.append({"field": "title", "message": f"title must be {MIN_MEETING_TITLE} to "
                                                     f"{MAX_MEETING_TITLE} characters."})
    start = _meeting_start(body.get("start"), now, details)

    minutes = body.get("durationMinutes")
    if type(minutes) is not int or not MIN_MEETING_MINUTES <= minutes <= MAX_MEETING_MINUTES:
        details.append({"field": "durationMinutes", "message": f"durationMinutes must be a whole number from "
                                                               f"{MIN_MEETING_MINUTES} to {MAX_MEETING_MINUTES}."})
    if details:
        raise validation_error(details)
    return {"title": title.strip(), "start": start, "durationMinutes": minutes}


# --- Connect Google Calendar (GET /auth/google/calendar/connect) -------------

DEFAULT_NEXT_PATH = "/settings"
MAX_NEXT_LENGTH = 200
# A path on our own site: "/" not followed by a second "/" (browsers read "//x" as another site), and
# only URL-safe characters: no "\" (browsers read "/\x" as "//x"), "#", ":", spaces or control characters.
NEXT_PATH = re.compile(r"/(?!/)[A-Za-z0-9\-._~/?=&%]*")


def check_next_path(value: str | None) -> str:
    """The page to come back to after Google: a relative path on our site, /settings by default."""
    if value is None:
        return DEFAULT_NEXT_PATH
    if len(value) > MAX_NEXT_LENGTH or not NEXT_PATH.fullmatch(value):
        raise validation_error([{"field": "next",
                                 "message": "next must be a path on this site that starts with \"/\"."}])
    return value
