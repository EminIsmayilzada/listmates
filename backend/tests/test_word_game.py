"""The Daily Word game (issue #17): word lists, scoring, the two endpoints and streaks."""
import random
from datetime import date, datetime, timedelta

import pytest

from app import dates, store
from app.config import TIMEZONE
from app.games import streaks, words
from app.models import ActivityEvent, Puzzle, PuzzleResult, User
from tests.conftest import auth

TODAY = date(2026, 12, 3)
WRONG = ["slate", "pious", "brown", "fight", "jumpy", "lemon"]  # none of them is "crane"


@pytest.fixture(autouse=True)
def today(monkeypatch):
    """Every test plays on TODAY (Baku)."""
    monkeypatch.setattr(dates, "today_in_baku", lambda: TODAY)


@pytest.fixture
def crane(monkeypatch):
    """Make today's answer "crane"."""
    monkeypatch.setattr(words, "daily_word", lambda day: "crane")


def guess(client, word, who="a"):
    return client.post("/api/v1/games/word/guess", json={"guess": word}, headers=auth(who))


def today_state(client, who="a"):
    return client.get("/api/v1/games/word/today", headers=auth(who))


def set_streak(client, user_id, current, longest, last):
    async def save():
        user = await User.get(user_id)
        user.currentStreak, user.longestStreak, user.lastStreakDate = current, longest, last
        await user.save()
    client.portal.call(save)


def game_events(client, user_id):
    async def find():
        return await ActivityEvent.find({"userId": user_id, "type": "game_played"}).to_list()
    return client.portal.call(find)


# --- Word lists and daily_word ---------------------------------------------------

def read_words(name):
    return (words.DATA_DIR / name).read_text(encoding="utf-8").split()


def test_word_files_are_big_enough_and_clean():
    answers, allowed = read_words("answers.txt"), read_words("allowed.txt")
    assert len(set(answers)) >= 300
    assert len(set(allowed)) >= 2000
    for word in answers + allowed:
        assert len(word) == 5 and word.isascii() and word.isalpha() and word.islower(), word
    assert set(answers) <= set(allowed)  # the file itself, not only the union made at load time
    # No plurals: the only answers ending in s end in ss (bless, chess).
    assert all(not word.endswith("s") or word.endswith("ss") for word in answers)


def test_daily_word_is_deterministic():
    assert words.daily_word(TODAY) == words.daily_word(date(2026, 12, 3))
    expected = sorted(read_words("answers.txt"))
    random.Random("listmates-words").shuffle(expected)
    assert words.daily_word(date(2026, 1, 1)) == expected[0]
    assert words.daily_word(TODAY) == expected[(TODAY - date(2026, 1, 1)).days % len(expected)]


def test_daily_word_changes_daily_and_repeats_after_the_whole_list():
    week = [words.daily_word(TODAY + timedelta(days=n)) for n in range(7)]
    assert len(set(week)) == 7
    assert all(word in words.ANSWERS for word in week)
    assert words.daily_word(TODAY + timedelta(days=len(words.ANSWERS))) == words.daily_word(TODAY)


def test_today_in_baku_uses_baku_time(monkeypatch):
    monkeypatch.undo()  # the real today_in_baku, not the fixture's
    assert dates.today_in_baku() == datetime.now(TIMEZONE).date()


def test_day_bounds_are_baku_midnights_in_utc():
    start, end = dates.day_bounds(TODAY)
    assert start.isoformat() == "2026-12-02T20:00:00+00:00"  # Baku is UTC+4
    assert end.isoformat() == "2026-12-03T20:00:00+00:00"


# --- score_guess ---------------------------------------------------------------

@pytest.mark.parametrize("guess_word, answer, expected", [
    ("crane", "crane", ["correct"] * 5),
    ("pious", "crane", ["absent"] * 5),
    ("slate", "crane", ["absent", "absent", "correct", "absent", "correct"]),
    # The answer's only e is used by the exact match, so the other e's are absent.
    ("eerie", "crane", ["absent", "absent", "present", "absent", "correct"]),
    # Two a's guessed, one in the answer: only the first is present.
    ("papal", "apple", ["present", "present", "correct", "absent", "present"]),
    # b twice in the answer: the exact match uses one, the other b is present.
    ("babes", "abbey", ["present", "present", "correct", "correct", "absent"]),
    # Three e's guessed, two in the answer (one exact): one more is present, the last is absent.
    ("geese", "sheep", ["absent", "present", "correct", "present", "absent"]),
])
def test_score_guess(guess_word, answer, expected):
    assert words.score_guess(guess_word, answer) == expected


# --- GET /games/word/today ------------------------------------------------------

def test_today_before_playing(client, crane):
    response = today_state(client)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data == {"date": "2026-12-03", "length": 5, "maxGuesses": 6, "guesses": [], "finished": False,
                    "solved": False, "answer": None, "score": None, "streak": {"current": 0, "longest": 0}}
    assert "crane" not in response.text


def test_same_word_for_everyone(client):
    answer = words.daily_word(TODAY)
    won = guess(client, answer, "a").json()["data"]
    lost = [guess(client, word, "b") for word in [w for w in WRONG + ["witch"] if w != answer][:6]][-1]
    assert won["answer"] == lost.json()["data"]["answer"] == answer
    assert client.portal.call(Puzzle.count) == 1


def test_needs_sign_in(client):
    assert client.get("/api/v1/games/word/today").status_code == 401
    assert client.post("/api/v1/games/word/guess", json={"guess": "crane"}).status_code == 401


# --- POST /games/word/guess -----------------------------------------------------

@pytest.mark.parametrize("body, message", [
    ({"guess": "cra"}, "Guesses are 5 letters."),
    ({"guess": "cranes"}, "Guesses are 5 letters."),
    ({"guess": "cr4ne"}, "Guesses are 5 letters."),
    ({"guess": "crâne"}, "Guesses are 5 letters."),
    ({"guess": 12345}, "Guesses are 5 letters."),
    ({}, "Guesses are 5 letters."),
    ({"guess": "zzzzz"}, "Not in the word list."),
    ({"guess": "qwert"}, "Not in the word list."),
])
def test_invalid_guesses(client, crane, body, message):
    response = client.post("/api/v1/games/word/guess", json=body, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"] == [{"field": "guess", "message": message}]
    assert today_state(client).json()["data"]["guesses"] == []  # nothing was counted


def test_guess_body_is_documented(client):
    """The route reads the raw body itself, so /docs only knows the body from openapi_extra."""
    operation = client.get("/openapi.json").json()["paths"]["/api/v1/games/word/guess"]["post"]
    body = operation["requestBody"]
    assert body["required"] is True
    content = body["content"]["application/json"]
    assert content["schema"]["required"] == ["guess"]
    assert content["schema"]["properties"]["guess"]["type"] == "string"
    assert content["example"] == {"guess": "crane"}


def test_unknown_field_and_bad_json(client, crane):
    response = client.post("/api/v1/games/word/guess", json={"guess": "slate", "x": 1}, headers=auth("a"))
    assert response.status_code == 400
    assert {"field": "x", "message": "Unknown field."} in response.json()["error"]["details"]
    response = client.post("/api/v1/games/word/guess", content=b"not json", headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_JSON"


def test_guess_is_stripped_and_lowercased(client, crane):
    data = guess(client, "  SLATE ").json()["data"]
    assert data["guesses"] == [{"word": "slate",
                                "result": ["absent", "absent", "correct", "absent", "correct"]}]


def test_answer_hidden_until_the_game_is_over(client, crane):
    for word in WRONG[:5]:
        response = guess(client, word)
        assert response.status_code == 200
        assert response.json()["data"]["answer"] is None
        assert response.json()["data"]["score"] is None
        assert "crane" not in response.text
    response = today_state(client)
    assert response.json()["data"]["finished"] is False
    assert "crane" not in response.text
    assert "solution" not in response.text
    assert response.json()["message"] == "Today's word game."


def test_win_in_three(client, crane):
    guess(client, "slate")
    second = guess(client, "pious")
    assert second.json()["message"] == "Not yet. 4 guesses left."
    response = guess(client, "crane")
    assert response.status_code == 200
    assert response.json()["message"] == "You got it in 3!"
    data = response.json()["data"]
    assert (data["finished"], data["solved"], data["score"], data["answer"]) == (True, True, 70, "crane")
    assert [g["word"] for g in data["guesses"]] == ["slate", "pious", "crane"]
    assert data["guesses"][2]["result"] == ["correct"] * 5
    assert data["streak"] == {"current": 1, "longest": 1}
    assert today_state(client).json()["data"] == data  # GET shows the same finished game


@pytest.mark.parametrize("count, score", [(1, 100), (2, 85), (6, 25)])
def test_score_by_number_of_guesses(client, crane, count, score):
    for word in WRONG[:count - 1]:
        guess(client, word)
    assert guess(client, "crane").json()["data"]["score"] == score


def test_lose_after_six(client, crane):
    responses = [guess(client, word) for word in WRONG]
    assert responses[4].json()["message"] == "Not yet. 1 guess left."
    last = responses[-1]
    assert last.status_code == 200
    assert last.json()["message"] == "Out of guesses. The word was CRANE."
    data = last.json()["data"]
    assert (data["finished"], data["solved"], data["score"], data["answer"]) == (True, False, 0, "crane")
    assert len(data["guesses"]) == 6
    assert data["streak"] == {"current": 1, "longest": 1}  # playing counts, not only solving


@pytest.mark.parametrize("moves", [["crane"], WRONG])
def test_409_after_finishing(client, crane, moves):
    for word in moves:
        guess(client, word)
    response = guess(client, "witch")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "GAME_ALREADY_FINISHED"
    # Body validation comes before business rules.
    assert guess(client, "zzzzz").status_code == 400
    assert len(today_state(client).json()["data"]["guesses"]) == len(moves)


def test_games_are_per_user(client, crane):
    guess(client, "crane", "a")
    data = today_state(client, "b").json()["data"]
    assert (data["guesses"], data["finished"], data["answer"]) == ([], False, None)
    assert guess(client, "slate", "b").status_code == 200


def test_game_played_event_saved_once(client, crane):
    guess(client, "slate")
    assert game_events(client, "user-a") == []
    guess(client, "crane")
    guess(client, "witch")  # 409: no second event
    events = game_events(client, "user-a")
    assert len(events) == 1
    data = events[0].data
    assert set(data) == {"kind", "solved", "score", "durationSeconds"}
    assert (data["kind"], data["solved"], data["score"]) == ("word", True, 85)
    assert isinstance(data["durationSeconds"], int) and data["durationSeconds"] >= 0


def test_result_saved_with_times(client, crane):
    guess(client, "slate")
    guess(client, "crane")

    async def load():
        return await PuzzleResult.find_one({"userId": "user-a"})
    result = client.portal.call(load)
    assert (result.kind, result.date, result.finished, result.solved, result.score) == \
        ("word", "2026-12-03", True, True, 85)
    assert result.guesses == ["slate", "crane"]
    assert result.startedAt is not None and result.finishedAt is not None
    assert isinstance(result.durationSeconds, int) and result.durationSeconds >= 0


# --- Streaks -------------------------------------------------------------------

@pytest.mark.parametrize("current, longest, last, expected", [
    (0, 0, None, (1, 1)),  # first game ever
    (4, 6, "2026-12-02", (5, 6)),  # played yesterday
    (6, 6, "2026-12-02", (7, 7)),  # a new longest streak
    (7, 9, "2026-11-29", (1, 9)),  # a gap: start again
    (3, 5, "2026-12-03", (3, 5)),  # already played today
])
def test_next_streak(current, longest, last, expected):
    assert streaks.next_streak(current, longest, last, TODAY) == expected


def test_streak_plus_one_after_yesterday(client, crane):
    set_streak(client, "user-a", 4, 4, "2026-12-02")
    assert today_state(client).json()["data"]["streak"] == {"current": 4, "longest": 4}
    data = guess(client, "crane").json()["data"]
    assert data["streak"] == {"current": 5, "longest": 5}
    saved = client.portal.call(store.get_streak, "user-a")
    assert saved == {"currentStreak": 5, "longestStreak": 5, "lastStreakDate": "2026-12-03"}


def test_streak_resets_after_a_gap(client, crane):
    set_streak(client, "user-a", 7, 9, "2026-11-29")
    # The old streak is broken: it shows 0 until the next game.
    assert today_state(client).json()["data"]["streak"] == {"current": 0, "longest": 9}
    data = guess(client, "crane").json()["data"]
    assert data["streak"] == {"current": 1, "longest": 9}


def test_streak_unchanged_twice_in_one_day(client):
    first = client.portal.call(streaks.record_game_day, "user-a", TODAY)
    second = client.portal.call(streaks.record_game_day, "user-a", TODAY)
    assert first == second == {"current": 1, "longest": 1}
    assert client.portal.call(store.get_streak, "user-a")["lastStreakDate"] == "2026-12-03"


def test_streak_next_day(client):
    client.portal.call(streaks.record_game_day, "user-a", TODAY)
    assert client.portal.call(streaks.record_game_day, "user-a", TODAY + timedelta(days=1)) == \
        {"current": 2, "longest": 2}


def test_record_game_day_unknown_user(client):
    assert client.portal.call(streaks.record_game_day, "user-nobody", TODAY) == {"current": 0, "longest": 0}


def test_record_game_day_retries_when_changed_meanwhile(client, monkeypatch):
    """If another game saves the streak between our read and our write, the save is refused
    and the streak is counted again from the new value."""
    set_streak(client, "user-a", 2, 2, "2026-12-01")
    real_get = store.get_streak
    calls = []

    async def get_then_change(user_id):
        saved = await real_get(user_id)
        if not calls:  # someone else plays (on 2026-12-02) right after our first read
            calls.append(1)
            await store.save_streak(user_id, "2026-12-01", 3, 3, "2026-12-02")
        return saved

    monkeypatch.setattr(store, "get_streak", get_then_change)
    assert client.portal.call(streaks.record_game_day, "user-a", TODAY) == {"current": 4, "longest": 4}


@pytest.mark.parametrize("saved, expected", [
    (None, {"current": 0, "longest": 0}),
    ({"currentStreak": 3, "longestStreak": 5, "lastStreakDate": "2026-12-03"}, {"current": 3, "longest": 5}),
    ({"currentStreak": 3, "longestStreak": 5, "lastStreakDate": "2026-12-02"}, {"current": 3, "longest": 5}),
    ({"currentStreak": 3, "longestStreak": 5, "lastStreakDate": "2026-12-01"}, {"current": 0, "longest": 5}),
])
def test_shown_streak(saved, expected):
    assert streaks.shown_streak(saved, TODAY) == expected


# --- Store: two requests at once ---------------------------------------------------

def test_puzzle_made_by_another_request_is_read_again(client, monkeypatch):
    """Our find says "none", another request inserts first, our insert hits the unique index."""
    def make_existing():
        return Puzzle(date="2026-12-03", kind="word", solution={"word": "theirs"}).insert()
    client.portal.call(make_existing)

    real_find_one = Puzzle.find_one
    calls = []

    def miss_first(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            async def nothing():
                return None
            return nothing()
        return real_find_one(*args, **kwargs)

    monkeypatch.setattr(Puzzle, "find_one", miss_first)
    puzzle = client.portal.call(store.get_or_create_puzzle, "2026-12-03", "word", {}, {"word": "mine"})
    assert puzzle.solution == {"word": "theirs"}
    monkeypatch.undo()
    assert client.portal.call(Puzzle.count) == 1


def test_result_made_by_another_request_is_read_again(client, monkeypatch):
    puzzle = client.portal.call(store.get_or_create_puzzle, "2026-12-03", "word", {}, {"word": "crane"})
    first = client.portal.call(store.start_puzzle_result, puzzle, "user-a")

    real_get = store.get_puzzle_result
    calls = []

    async def miss_first(puzzle_id, user_id):
        calls.append(1)
        return None if len(calls) == 1 else await real_get(puzzle_id, user_id)

    monkeypatch.setattr(store, "get_puzzle_result", miss_first)
    again = client.portal.call(store.start_puzzle_result, puzzle, "user-a")
    assert again.id == first.id


def test_add_word_guess_refuses_a_stale_count(client):
    puzzle = client.portal.call(store.get_or_create_puzzle, "2026-12-03", "word", {}, {"word": "crane"})
    result = client.portal.call(store.start_puzzle_result, puzzle, "user-a")
    assert client.portal.call(store.add_word_guess, result.id, 0, "slate", None) is True
    assert client.portal.call(store.add_word_guess, result.id, 0, "pious", None) is False  # someone was first
    finish = {"solved": True, "score": 85, "durationSeconds": 1, "finishedAt": None}
    assert client.portal.call(store.add_word_guess, result.id, 1, "crane", finish) is True
    assert client.portal.call(store.add_word_guess, result.id, 2, "witch", None) is False  # finished
    saved = client.portal.call(store.get_puzzle_result, puzzle.id, "user-a")
    assert (saved.guesses, saved.finished) == (["slate", "crane"], True)


def test_reset_empties_games(client, crane):
    guess(client, "crane")
    client.portal.call(store.reset)
    assert client.portal.call(Puzzle.count) == 0
    assert client.portal.call(PuzzleResult.count) == 0
