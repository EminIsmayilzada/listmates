"""POST /api/v1/lists/{list_id}/items/{item_id}/break-into-steps (issue #23). ask_json is mocked."""
import pytest

from app import ai, metrics
from app.models import ActivityEvent, Follow
from tests.conftest import auth

# Seed data: list_102 is user-a's Network list (item_4 "Go to the gym", item_5 "Read 20 pages"),
# list_103 is user-a's Personal list (item_6 "Prepare for SE midterm", item_7).
URL = "/api/v1/lists/{}/items/{}/break-into-steps"
STEPS = ["Collect the lecture slides", "Read chapters 1 to 4", "Solve last year's midterm"]


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace ask_json; `fake_ai.calls` holds every call, `fake_ai.answer` is what it returns
    (an exception instance is raised instead)."""
    class FakeAi:
        calls: list[dict] = []
        answer: object = {"steps": STEPS}

    async def fake_ask_json(system, user, max_tokens=800):
        FakeAi.calls.append({"system": system, "user": user, "max_tokens": max_tokens})
        if isinstance(FakeAi.answer, Exception):
            raise FakeAi.answer
        return FakeAi.answer

    FakeAi.calls = []
    monkeypatch.setattr(ai, "ask_json", fake_ask_json)
    return FakeAi


def follow(client, follower, following, status="accepted"):
    async def save():
        await Follow(followerId=follower, followingId=following, status=status).insert()
    client.portal.call(save)


# --- Success -----------------------------------------------------------------

def test_success(client, fake_ai):
    response = client.post(URL.format("list_103", "item_6"), headers=auth("a"))
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Here are some steps.",
        "data": {"listId": "list_103", "itemId": "item_6", "task": "Prepare for SE midterm", "steps": STEPS},
    }


def test_only_the_task_text_is_sent(client, fake_ai):
    client.post(URL.format("list_103", "item_6"), headers=auth("a"))
    [call] = fake_ai.calls
    assert call["user"] == "Prepare for SE midterm"
    assert call["max_tokens"] == 1500
    assert call["system"].startswith("You split a to-do task into small, concrete steps")
    # Nothing else from the list: not the title, description, notes or the other task.
    for other in ("SE midterm prep", "Pressman", "Email Kamran"):
        assert other not in call["system"] and other not in call["user"]


def test_nothing_is_saved(client, fake_ai):
    before = client.get("/api/v1/lists/list_103", headers=auth("a")).json()["data"]
    events_before = client.portal.call(ActivityEvent.count)
    client.post(URL.format("list_103", "item_6"), headers=auth("a"))
    assert client.get("/api/v1/lists/list_103", headers=auth("a")).json()["data"] == before
    assert client.portal.call(ActivityEvent.count) == events_before


def test_steps_are_cleaned(client, fake_ai):
    fake_ai.answer = {"steps": ["  Step one  ", "", "   ", "x" * 150, "Two", "Three", "Four", "Five",
                                "Six", "Seven", "Eight"]}
    steps = client.post(URL.format("list_103", "item_6"), headers=auth("a")).json()["data"]["steps"]
    assert steps == ["Step one", "x" * 120, "Two", "Three", "Four", "Five", "Six"]


# --- Who may ask -------------------------------------------------------------

def test_needs_sign_in(client, fake_ai):
    response = client.post(URL.format("list_103", "item_6"))
    assert response.status_code == 401
    assert fake_ai.calls == []


def test_follower_who_can_see_the_list_gets_403(client, fake_ai):
    follow(client, "user-b", "user-a")
    assert client.get("/api/v1/lists/list_102", headers=auth("b")).status_code == 200  # can see it
    response = client.post(URL.format("list_102", "item_4"), headers=auth("b"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert fake_ai.calls == []


def test_admin_is_not_the_owner_either(client, fake_ai):
    assert client.post(URL.format("list_103", "item_6"), headers=auth("admin")).status_code == 403


@pytest.mark.parametrize("list_id, item_id", [
    ("list_103", "item_6"),  # user-a's Personal list
    ("list_102", "item_4"),  # user-a's Network list, and user-b does not follow user-a
    ("list_999", "item_6"),  # does not exist
])
def test_list_they_cannot_see_is_404(client, fake_ai, list_id, item_id):
    follow(client, "user-b", "user-a", status="pending")  # a pending request does not count
    response = client.post(URL.format(list_id, item_id), headers=auth("b"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "LIST_NOT_FOUND"
    assert fake_ai.calls == []


def test_unknown_item_is_404(client, fake_ai):
    # item_22 exists, but in user-b's list_203, not in list_103.
    for item_id in ("item_9999", "item_22"):
        response = client.post(URL.format("list_103", item_id), headers=auth("a"))
        assert response.status_code == 404
        assert response.json()["error"] == {"code": "ITEM_NOT_FOUND",
                                            "message": f"No task with ID {item_id} was found in this list."}
    assert fake_ai.calls == []


@pytest.mark.parametrize("item_id", ["item_", "item_abc", "6", "item_6x", "ITEM_6"])
def test_bad_item_id_is_400(client, fake_ai, item_id):
    response = client.post(URL.format("list_103", item_id), headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [{"field": "itemId", "message": "Item IDs look like item_1001."}]


def test_id_format_is_checked_before_visibility(client, fake_ai):
    # user-b cannot see list_103, but a bad item ID is still answered with 400, not 404.
    assert client.post(URL.format("list_103", "bad"), headers=auth("b")).status_code == 400
    response = client.post(URL.format("bad", "item_6"), headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "id"


# --- AI failures -------------------------------------------------------------

def assert_ai_unavailable(response):
    assert response.status_code == 503
    assert response.json() == {"success": False, "error": {
        "code": "AI_UNAVAILABLE",
        "message": "The AI helper isn't available right now. Please try again in a minute."}}


def test_ai_error_is_503(client, fake_ai):
    fake_ai.answer = ai.AiError("The AI provider answered 429 (rate_limit_exceeded)")
    assert_ai_unavailable(client.post(URL.format("list_103", "item_6"), headers=auth("a")))


@pytest.mark.parametrize("answer", [
    {"steps": ["Only one step"]},
    {"steps": ["One", "  ", "", "Two"]},          # only 2 left after dropping empty ones
    {"steps": "Do it all at once"},               # not a list
    {"steps": ["One", 2, "Three", "Four"]},       # not all strings
    {"steps": [["nested"], ["lists"], ["here"]]},
    {"steps": None},
    {"ideas": ["One", "Two", "Three"]},           # wrong key
])
def test_bad_ai_answer_is_503(client, fake_ai, answer):
    fake_ai.answer = answer
    assert_ai_unavailable(client.post(URL.format("list_103", "item_6"), headers=auth("a")))


# --- Metrics (the fake ask_json records nothing, so every count here comes from the route) -------

def test_unusable_steps_count_as_ai_failure(client, fake_ai):
    metrics.reset()
    fake_ai.answer = {"steps": ["Only one step"]}
    client.post(URL.format("list_103", "item_6"), headers=auth("a"))
    assert metrics.count("ai_failure", minutes=5) == 1
    assert metrics.count("ai_unusable", minutes=5) == 1  # so monitoring counts this call once
    metrics.reset()


def test_ask_json_failure_is_not_counted_twice(client, fake_ai):
    metrics.reset()
    fake_ai.answer = ai.AiError("timeout")  # the real ask_json records this failure itself
    client.post(URL.format("list_103", "item_6"), headers=auth("a"))
    assert metrics.count("ai_failure", minutes=5) == 0
    metrics.reset()


def test_good_steps_record_no_failure(client, fake_ai):
    metrics.reset()
    client.post(URL.format("list_103", "item_6"), headers=auth("a"))
    assert metrics.count("ai_failure", minutes=5) == 0
    metrics.reset()
