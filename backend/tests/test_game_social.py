"""The word game leaderboard and reminders (issue #18), and today's tasks (issue #19)."""
from datetime import date, timedelta

import pytest

from app import dates, store
from app.games import words
from app.models import Follow, Notification, PuzzleResult, TodoList, User
from tests.conftest import auth

# The leaderboard and reminders run on the real "today": reminders are dated with the real clock.


@pytest.fixture(autouse=True)
def crane(monkeypatch):
    """Make today's answer "crane"."""
    monkeypatch.setattr(words, "daily_word", lambda day: "crane")


def follow(client, follower, following, status="accepted"):
    client.portal.call(lambda: Follow(followerId=follower, followingId=following, status=status).insert())


def add_user(client, user_id, name):
    client.portal.call(lambda: User(id=user_id, name=name, email=f"{user_id}@listmates.test").insert())


def guess(client, word, who="a"):
    response = client.post("/api/v1/games/word/guess", json={"guess": word}, headers=auth(who))
    assert response.status_code == 200, response.text
    return response


def play_as(client, user_id, guesses, finished=False, solved=False, score=0):
    """Save a result for a user who has no test token, as if they had played."""
    async def save():
        puzzle = await store.get_or_create_puzzle(dates.today_in_baku().isoformat(), "word",
                                                  {"length": 5, "maxGuesses": 6}, {"word": "crane"})
        await PuzzleResult(puzzleId=puzzle.id, userId=user_id, kind="word", date=puzzle.date,
                           guesses=guesses, finished=finished, solved=solved, score=score).insert()
    client.portal.call(save)


def leaderboard(client, who="a"):
    response = client.get("/api/v1/games/word/leaderboard", headers=auth(who))
    assert response.status_code == 200, response.text
    return response


def remind(client, user_id, who="a"):
    return client.post(f"/api/v1/games/remind/{user_id}", headers=auth(who))


def reminders(client):
    return client.portal.call(lambda: Notification.find({"type": "game_reminder"}).to_list())


# --- Leaderboard ------------------------------------------------------------------

def test_leaderboard_is_me_and_accepted_follows_only(client):
    follow(client, "user-a", "user-b")
    follow(client, "user-a", "admin", status="pending")  # not accepted: not on the board
    follow(client, "admin", "user-a")  # follows me, but I don't follow them
    rows = leaderboard(client).json()["data"]
    assert sorted(row["userId"] for row in rows) == ["user-a", "user-b"]
    me = next(row for row in rows if row["isMe"])
    assert me == {"userId": "user-a", "name": "Aysel Mammadova", "avatarUrl": None, "played": False,
                  "finished": False, "solved": False, "guessesUsed": 0, "score": None,
                  "currentStreak": 0, "isMe": True, "canRemind": False}


def test_leaderboard_with_nobody_followed(client):
    rows = leaderboard(client).json()["data"]
    assert [row["userId"] for row in rows] == ["user-a"]
    assert leaderboard(client).json()["message"] == "Today's leaderboard."


def test_leaderboard_order(client):
    for user_id, name in [("user-c", "Cavid"), ("user-d", "Dilara"), ("user-e", "Elnur"), ("user-f", "Aaron")]:
        add_user(client, user_id, name)
    for user_id in ["user-b", "user-c", "user-d", "user-e", "user-f"]:
        follow(client, "user-a", user_id)

    for word in ["slate", "pious", "brown", "crane"]:  # Leyla: solved in 4
        guess(client, word, "b")
    for word in ["slate", "crane"]:  # me: solved in 2
        guess(client, word, "a")
    play_as(client, "user-c", ["slate", "pious", "brown", "fight", "jumpy", "lemon"], finished=True)  # lost
    play_as(client, "user-d", ["slate", "pious"])  # still playing

    rows = leaderboard(client).json()["data"]
    assert [row["userId"] for row in rows] == ["user-a", "user-b", "user-c", "user-d", "user-f", "user-e"]
    by_id = {row["userId"]: row for row in rows}
    assert (by_id["user-a"]["guessesUsed"], by_id["user-a"]["score"], by_id["user-a"]["currentStreak"]) == (2, 85, 1)
    assert (by_id["user-b"]["solved"], by_id["user-b"]["guessesUsed"], by_id["user-b"]["score"]) == (True, 4, 55)
    assert (by_id["user-c"]["finished"], by_id["user-c"]["solved"], by_id["user-c"]["score"]) == (True, False, 0)
    assert (by_id["user-d"]["played"], by_id["user-d"]["finished"], by_id["user-d"]["score"]) == (True, False, None)
    assert (by_id["user-e"]["played"], by_id["user-e"]["guessesUsed"]) == (False, 0)


def test_leaderboard_never_shows_guesses(client):
    follow(client, "user-b", "user-a")
    guess(client, "slate", "a")
    guess(client, "pious", "a")
    response = leaderboard(client, "b")
    row = next(row for row in response.json()["data"] if row["userId"] == "user-a")
    assert row["guessesUsed"] == 2
    assert not {"guesses", "result", "answer"} & set(row)
    for secret in ["slate", "pious", "crane", "absent", "present", "correct"]:
        assert secret not in response.text


def test_can_remind(client):
    for user_id, name in [("user-c", "Cavid"), ("user-d", "Dilara")]:
        add_user(client, user_id, name)
    for user_id in ["user-b", "user-c", "user-d"]:
        follow(client, "user-a", user_id)
    guess(client, "slate", "b")  # Leyla has played (started)
    assert remind(client, "user-c").status_code == 201  # Cavid already reminded today

    by_id = {row["userId"]: row for row in leaderboard(client).json()["data"]}
    assert by_id["user-a"]["canRemind"] is False  # me
    assert by_id["user-b"]["canRemind"] is False  # played
    assert by_id["user-c"]["canRemind"] is False  # reminded
    assert by_id["user-d"]["canRemind"] is True


def test_shown_streak_on_the_leaderboard(client):
    follow(client, "user-a", "user-b")
    today = dates.today_in_baku()

    async def set_streaks():
        leyla = await User.get("user-b")
        leyla.currentStreak, leyla.longestStreak = 5, 5
        leyla.lastStreakDate = (today - timedelta(days=1)).isoformat()  # still alive today
        await leyla.save()
        aysel = await User.get("user-a")
        aysel.currentStreak, aysel.longestStreak = 9, 9
        aysel.lastStreakDate = (today - timedelta(days=3)).isoformat()  # broken
        await aysel.save()
    client.portal.call(set_streaks)

    by_id = {row["userId"]: row for row in leaderboard(client).json()["data"]}
    assert by_id["user-b"]["currentStreak"] == 5
    assert by_id["user-a"]["currentStreak"] == 0


# --- Reminders --------------------------------------------------------------------

def test_remind_creates_a_notification(client):
    follow(client, "user-a", "user-b")
    response = remind(client, "user-b")
    assert response.status_code == 201
    assert response.json()["data"] == {"userId": "user-b", "name": "Leyla Hasanova"}
    assert response.json()["message"] == "Reminder sent to Leyla Hasanova."
    [sent] = reminders(client)
    assert (sent.userId, sent.actorId, sent.type, sent.read) == ("user-b", "user-a", "game_reminder", False)
    assert sent.text == "Aysel Mammadova reminded you to play today's Daily Word."


@pytest.mark.parametrize("target, follow_status", [
    ("user-b", None),  # not followed
    ("user-b", "pending"),  # request not accepted yet
    ("user-nobody", None),  # no such user
    ("user-a", None),  # myself
])
def test_remind_404(client, target, follow_status):
    if follow_status:
        follow(client, "user-a", target, status=follow_status)
    follow(client, "user-b", "user-a")  # being followed by them is not enough
    response = remind(client, target)
    assert response.status_code == 404
    assert response.json()["error"] == {"code": "USER_NOT_FOUND", "message": f"No user with ID {target} was found."}
    assert reminders(client) == []


def test_remind_follow_of_a_deleted_user(client):
    follow(client, "user-a", "user-gone")
    assert remind(client, "user-gone").status_code == 404


def test_remind_409_already_played(client):
    follow(client, "user-a", "user-b")
    guess(client, "slate", "b")
    response = remind(client, "user-b")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ALREADY_PLAYED"
    assert response.json()["error"]["message"] == "Leyla Hasanova has already played today's Daily Word."
    assert reminders(client) == []


def test_remind_409_second_reminder(client):
    follow(client, "user-a", "user-b")
    assert remind(client, "user-b").status_code == 201
    response = remind(client, "user-b")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REMINDER_ALREADY_SENT"
    assert response.json()["error"]["message"] == "You've already reminded Leyla Hasanova today."
    assert len(reminders(client)) == 1


def test_yesterdays_reminder_and_other_peoples_reminders_dont_count(client):
    follow(client, "user-a", "user-b")
    follow(client, "admin", "user-b")
    start, _ = dates.day_bounds(dates.today_in_baku())

    async def old_reminder():
        await Notification(userId="user-b", type="game_reminder", actorId="user-a",
                           createdAt=start - timedelta(minutes=1)).insert()
    client.portal.call(old_reminder)
    assert remind(client, "user-b", "admin").status_code == 201  # the admin reminds first today
    assert remind(client, "user-b", "a").status_code == 201


def test_remind_needs_sign_in(client):
    assert client.post("/api/v1/games/remind/user-b").status_code == 401
    assert client.get("/api/v1/games/word/leaderboard").status_code == 401


def test_reset_empties_notifications(client):
    follow(client, "user-a", "user-b")
    remind(client, "user-b")
    client.portal.call(store.reset)
    assert reminders(client) == []


# --- Today's tasks ----------------------------------------------------------------

def set_today(monkeypatch, day: str):
    monkeypatch.setattr(dates, "today_in_baku", lambda: date.fromisoformat(day))


def change_item(client, list_id, item_id, **fields):
    async def save():
        doc = await TodoList.get(list_id)
        for item in doc.items:
            if item.id == item_id:
                for name, value in fields.items():
                    setattr(item, name, value)
        await doc.save()
    client.portal.call(save)


def tasks_today(client, who="a"):
    response = client.get("/api/v1/me/tasks/today", headers=auth(who))
    assert response.status_code == 200, response.text
    return response.json()


def test_tasks_today_due_first_then_daily(client, monkeypatch):
    set_today(monkeypatch, "2026-11-30")  # "Deep Work" is due that day
    body = tasks_today(client)
    assert body["data"] == [
        {"listId": "list_101", "listTitle": "Books to read", "itemId": "item_2", "text": "Deep Work",
         "dueDate": "2026-11-30", "repeatDaily": False},
        {"listId": "list_102", "listTitle": "Daily habits", "itemId": "item_4", "text": "Go to the gym",
         "dueDate": None, "repeatDaily": True},
        {"listId": "list_102", "listTitle": "Daily habits", "itemId": "item_5", "text": "Read 20 pages",
         "dueDate": None, "repeatDaily": True},
    ]
    assert body["message"] == "You have 3 tasks for today."


def test_tasks_today_other_dates_and_done_ones_left_out(client, monkeypatch):
    set_today(monkeypatch, "2026-12-25")  # nothing is due
    change_item(client, "list_102", "item_4", done=True)  # gym done today
    assert [task["itemId"] for task in tasks_today(client)["data"]] == ["item_5"]
    change_item(client, "list_102", "item_5", done=True)
    assert tasks_today(client) == {"success": True, "message": "You have 0 tasks for today.", "data": []}


def test_tasks_today_done_due_task_left_out(client, monkeypatch):
    set_today(monkeypatch, "2026-11-30")
    change_item(client, "list_101", "item_2", done=True)
    assert [task["itemId"] for task in tasks_today(client)["data"]] == ["item_4", "item_5"]


def test_daily_task_due_today_counts_as_due(client, monkeypatch):
    set_today(monkeypatch, "2026-11-30")
    change_item(client, "list_102", "item_5", dueDate="2026-11-30")
    assert [task["itemId"] for task in tasks_today(client)["data"]] == ["item_2", "item_5", "item_4"]


def test_tasks_today_not_other_users_lists(client, monkeypatch):
    set_today(monkeypatch, "2026-11-18")  # Leyla's "Email my supervisor" is due
    assert [task["itemId"] for task in tasks_today(client, "a")["data"]] == ["item_4", "item_5"]
    assert [task["itemId"] for task in tasks_today(client, "b")["data"]] == ["item_22"]


def test_tasks_today_assigned_items_of_other_lists(client, monkeypatch):
    set_today(monkeypatch, "2026-11-18")
    change_item(client, "list_203", "item_22", assignees=["user-a"])  # due today, assigned to me
    change_item(client, "list_203", "item_23", assignees=["user-a"], repeatDaily=True)  # daily, assigned
    change_item(client, "list_202", "item_21", repeatDaily=True)  # daily, not assigned to me
    change_item(client, "list_202", "item_20", assignees=["user-a"], repeatDaily=True)  # assigned but done
    data = tasks_today(client, "a")["data"]
    assert [(task["listId"], task["itemId"]) for task in data] == [
        ("list_203", "item_22"), ("list_102", "item_4"), ("list_102", "item_5"), ("list_203", "item_23")]
    assert data[0]["listTitle"] == "Thesis to-dos"


def test_tasks_today_needs_sign_in(client):
    assert client.get("/api/v1/me/tasks/today").status_code == 401
