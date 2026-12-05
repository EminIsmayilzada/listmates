"""Fill a development database with demo data: python -m app.seed (run from backend/).

It DROPS every collection in the database named in MONGODB_DB (so old indexes are rebuilt
from the models), then inserts:
- the 3 mock users and the 9 seed lists (the same ones the app loads on startup),
- an accepted follow: user-b follows user-a, so Leyla can see Aysel's network lists,
- about two months of activity_events for user-a and user-b, so the monthly report has data.

It refuses to run unless MONGODB_DB starts with "listmates", so it can never wipe another database,
and it never runs with APP_ENV=production (the production database is called "listmates" too).
The events come from a fixed random seed: the same day always gives the same data.

    python -m app.seed --copy-activity-to you@gmail.com

copies user-a's demo activity_events to the existing user with that email (sign in with Google
once first), so your own account has data for the monthly report. Nothing is emptied or dropped.
Each run adds another copy, so run it once.
"""
import argparse
import asyncio
import random
import sys
from datetime import date, datetime, time, timedelta, timezone

from app import db, store
from app.config import settings
from app.mock_data import seed_lists
from app.models import ActivityEvent, Follow, User

DB_PREFIX = "listmates"
DAYS = 60  # how many days of history, ending yesterday

# How each demo user behaves. Probabilities are per day (or per task for complete/miss).
PROFILES = {
    # Aysel: busy and steady, does her daily habits, gets better in the second month.
    "user-a": {"habit_done": (0.65, 0.85), "new_tasks": (0, 3), "complete": 0.75, "miss": 0.15,
               "game": 0.3, "nudge": 0.12, "nudged_by": "user-b"},
    # Leyla: fewer tasks, plays the daily games more often.
    "user-b": {"habit_done": (0.0, 0.0), "new_tasks": (0, 2), "complete": 0.65, "miss": 0.2,
               "game": 0.6, "nudge": 0.08, "nudged_by": "user-a"},
}


class SeedRefused(Exception):
    """MONGODB_DB is not a ListMates database, or this is production."""


class CopyFailed(Exception):
    """--copy-activity-to: no user with that email, or no demo events to copy."""


def check_not_production() -> None:
    if settings.APP_ENV == "production":
        raise SeedRefused("APP_ENV is production; the seed is for development databases only.")


def check_database_name(name: str) -> None:
    if not name.startswith(DB_PREFIX):
        raise SeedRefused(f'MONGODB_DB is "{name}"; the seed only runs on databases whose name '
                          f'starts with "{DB_PREFIX}".')


# --- Activity events ---------------------------------------------------------

def _at(day: date, rng: random.Random) -> datetime:
    """A random moment between 08:00 and 23:00 Baku time (04:00-19:00 UTC) on that day."""
    seconds = rng.randint(4 * 3600, 19 * 3600)
    return datetime.combine(day, time(), tzinfo=timezone.utc) + timedelta(seconds=seconds)


def build_events(user_id: str, today: date) -> list[ActivityEvent]:
    """About two months of task, nudge and game events for one user, oldest first."""
    profile = PROFILES[user_id]
    rng = random.Random(f"listmates-{user_id}")
    lists = [lst for lst in seed_lists().values() if lst["ownerId"] == user_id]
    habits = [(lst["id"], item["id"]) for lst in lists for item in lst["items"] if item["repeatDaily"]]
    tasks = [(lst["id"], item["id"]) for lst in lists for item in lst["items"] if not item["repeatDaily"]]

    events = []

    def add(type_, moment, list_id=None, item_id=None, **extra):
        events.append(ActivityEvent(userId=user_id, type=type_, listId=list_id, itemId=item_id,
                                    createdAt=moment, **extra))

    first_day = today - timedelta(days=DAYS)
    for offset in range(DAYS):
        day = first_day + timedelta(days=offset)
        # Daily habits: done or missed every day; the chance grows from the first to the second month.
        start, end = profile["habit_done"]
        done_chance = start + (end - start) * offset / (DAYS - 1)
        for list_id, item_id in habits:
            if rng.random() < done_chance:
                add("task_completed", _at(day, rng), list_id, item_id)
            else:
                add("task_missed", datetime.combine(day, time(19, 59), tzinfo=timezone.utc),
                    list_id, item_id)

        # One-off tasks: created today, then completed or missed a few days later (if that is in the past).
        for _ in range(rng.randint(*profile["new_tasks"])):
            list_id, item_id = rng.choice(tasks)
            created = _at(day, rng)
            add("task_created", created, list_id, item_id)
            outcome = rng.random()
            later = day + timedelta(days=rng.randint(0, 4))
            if later >= today:
                continue
            finished = max(_at(later, rng), created + timedelta(minutes=5))
            if outcome < profile["complete"]:
                add("task_completed", finished, list_id, item_id)
            elif outcome < profile["complete"] + profile["miss"]:
                add("task_missed", finished, list_id, item_id)

        if rng.random() < profile["game"]:
            kind = rng.choice(["word", "sudoku"])
            solved = rng.random() < 0.8
            add("game_played", _at(day, rng),
                data={"kind": kind, "solved": solved, "score": rng.randint(50, 100) if solved else 0,
                      "durationSeconds": rng.randint(60, 900)})

        if rng.random() < profile["nudge"]:
            list_id, item_id = rng.choice(tasks)
            add("nudge_received", _at(day, rng), list_id, item_id, actorId=profile["nudged_by"])

    events.sort(key=lambda event: event.createdAt)
    return events


# --- Running the seed --------------------------------------------------------

async def empty_database() -> None:
    """Delete every document in every collection (indexes stay)."""
    database = User.get_motor_collection().database
    for name in await database.list_collection_names():
        await database[name].delete_many({})


async def seed_database(today: date | None = None) -> dict[str, int]:
    """Empty the connected database and insert the demo data. Returns how many documents went in."""
    today = today or datetime.now(timezone.utc).date()
    await empty_database()
    await store.insert_seed_data()
    now = datetime.now(timezone.utc)
    await Follow(followerId="user-b", followingId="user-a", status="accepted",
                 createdAt=now, acceptedAt=now).insert()
    events = [event for user_id in PROFILES for event in build_events(user_id, today)]
    await ActivityEvent.insert_many(events)
    return {"users": await User.count(), "lists": await store.count_lists(),
            "follows": await Follow.count(), "activity_events": await ActivityEvent.count()}


DEMO_USER = "user-a"


async def copy_activity(email: str) -> int:
    """Copy DEMO_USER's activity events to the user with this email. Returns how many were copied.

    The copies get new document IDs; listId and itemId still point at the demo user's lists, which
    the monthly report does not need. Nothing is deleted.
    """
    target = await User.find_one({"email": email})
    if target is None:
        raise CopyFailed(f"There is no user with the email {email}. Sign in with Google once first.")
    events = await ActivityEvent.find({"userId": DEMO_USER}).sort("+createdAt").to_list()
    if not events:
        raise CopyFailed(f'{DEMO_USER} has no activity events. Run "python -m app.seed" first.')
    copies = [ActivityEvent(**event.model_dump(exclude={"id", "revision_id", "userId"}), userId=target.id)
              for event in events]
    await ActivityEvent.insert_many(copies)
    return len(copies)


async def main(copy_activity_to: str | None = None) -> None:
    check_not_production()  # before connecting at all
    check_database_name(settings.MONGODB_DB)
    if copy_activity_to is not None:
        await db.init_db()  # no dropping: the user's account and data stay
        try:
            copied = await copy_activity(copy_activity_to)
        finally:
            db.close_db()
        print(f'Copied {copied} activity events from {DEMO_USER} to {copy_activity_to} '
              f'in database "{settings.MONGODB_DB}".')
        return

    await db.init_db(drop_collections=True)  # drop before Beanie creates the indexes
    try:
        counts = await seed_database()
    finally:
        db.close_db()
    summary = ", ".join(f"{count} {name}" for name, count in counts.items())
    print(f'Seeded database "{settings.MONGODB_DB}": {summary}.')


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.seed", description="Fill a ListMates database with demo data.")
    parser.add_argument("--copy-activity-to", metavar="EMAIL",
                        help=f"copy {DEMO_USER}'s demo activity events to the existing user with this email "
                             "(nothing is emptied)")
    return parser.parse_args(argv)


if __name__ == "__main__":
    arguments = parse_args()
    try:
        asyncio.run(main(copy_activity_to=arguments.copy_activity_to))
    except SeedRefused as error:
        sys.exit(f"Refusing to seed: {error}")
    except CopyFailed as error:
        sys.exit(f"Could not copy: {error}")
