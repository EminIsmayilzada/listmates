"""Group meetings with Google Meet (issue #15).

A member schedules a meeting: it becomes an event in their own primary Google Calendar with a
new Meet link, and every member is invited by email (Google sends the invitations).
"""
import uuid
from datetime import datetime, timedelta

from app import google_api, store
from app.config import TIMEZONE, settings

# conferenceDataVersion=1: let us ask for a Meet link. sendUpdates=all: Google emails the invitations.
MEETING_URL = f"{google_api.CALENDAR_EVENTS_URL}?conferenceDataVersion=1&sendUpdates=all"


def _local(moment: datetime) -> str:
    """Wall-clock time without an offset; Google reads it in the event's timeZone."""
    return moment.astimezone(TIMEZONE).strftime("%Y-%m-%dT%H:%M:%S")


def event_body(group: dict, title: str, start: datetime, end: datetime, emails: list[str]) -> dict:
    link = f"{settings.FRONTEND_URL.rstrip('/')}/groups/{group['id']}"
    return {
        "summary": title,
        "description": f"Meeting of the ListMates group '{group['name']}': {link}",
        "start": {"dateTime": _local(start), "timeZone": TIMEZONE.key},
        "end": {"dateTime": _local(end), "timeZone": TIMEZONE.key},
        "attendees": [{"email": email} for email in emails],
        "conferenceData": {"createRequest": {
            "requestId": uuid.uuid4().hex,  # new for each meeting, so Google makes a new Meet room
            "conferenceSolutionKey": {"type": "hangoutsMeet"},
        }},
    }


def meet_link(event: dict) -> str | None:
    """The Meet link Google made, or None if it is not ready (Google can create it a bit later)."""
    link = event.get("hangoutLink")
    if not link:
        entry_points = (event.get("conferenceData") or {}).get("entryPoints") or []
        link = next((entry.get("uri") for entry in entry_points if entry.get("entryPointType") == "video"), None)
    return link if isinstance(link, str) and link.startswith("https://") else None


async def create_meeting(organizer_id: str, group: dict, title: str, start: datetime,
                         duration_minutes: int) -> dict:
    """Create the event in the organizer's calendar. Returns {eventId, meetLink, htmlLink, start, end}
    with start and end as ISO times with the Baku offset. Raises google_api.GoogleApiError."""
    end = start + timedelta(minutes=duration_minutes)
    emails = await store.emails_of(group["memberIds"])
    response = await google_api.request(organizer_id, "POST", MEETING_URL,
                                        json=event_body(group, title, start, end, emails))
    try:
        event = response.json()
        event_id = event["id"]
    except (ValueError, KeyError, TypeError):
        raise google_api.GoogleApiError("Google's answer had no event ID") from None
    return {
        "eventId": event_id,
        "meetLink": meet_link(event),
        "htmlLink": event.get("htmlLink"),
        "start": start.astimezone(TIMEZONE).isoformat(),
        "end": end.astimezone(TIMEZONE).isoformat(),
    }
