"""CRUD, authentication, authorization and the greeting page."""
from conftest import auth

NEW_LIST = {
    "title": "Gifts for December",
    "description": "Ideas for the New Year.",
    "visibility": "personal",
    "items": [{"text": "Book for Leyla", "dueDate": "2026-12-20"}, {"text": "Scarf for Mom"}],
}


# --- CRUD as the owner -----------------------------------------------------

def test_user_a_lists_only_her_lists(client):
    response = client.get("/api/v1/lists", headers=auth("a"))
    body = response.json()
    assert response.status_code == 200
    assert body["success"] is True
    assert body["meta"] == {"total": 6, "page": 1, "perPage": 10}
    assert {lst["ownerId"] for lst in body["data"]} == {"user-a"}


def test_paging_and_visibility_filter(client):
    body = client.get("/api/v1/lists?page=1&perPage=2", headers=auth("a")).json()
    assert [lst["id"] for lst in body["data"]] == ["list_101", "list_102"]
    public = client.get("/api/v1/lists?visibility=public", headers=auth("a")).json()
    assert public["meta"]["total"] == 4


def test_get_own_list(client):
    response = client.get("/api/v1/lists/list_101", headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"]["title"] == "Books to read"


def test_create_list(client):
    response = client.post("/api/v1/lists", json=NEW_LIST, headers=auth("a"))
    data = response.json()["data"]
    assert response.status_code == 201
    assert response.headers["Location"] == "/api/v1/lists/list_301"
    assert data["id"] == "list_301"
    assert data["ownerId"] == "user-a"
    assert data["items"][1] == {"id": "item_1002", "text": "Scarf for Mom", "done": False,
                                "dueDate": None, "repeatDaily": False, "missedOn": []}


def test_create_uses_defaults(client):
    data = client.post("/api/v1/lists", json={"title": "  Plain list  "}, headers=auth("b")).json()["data"]
    assert data["title"] == "Plain list"
    assert data["visibility"] == "personal"
    assert data["description"] == ""
    assert data["items"] == []


def test_update_list(client):
    body = {"title": "SE midterm prep", "visibility": "network",
            "items": [{"text": "Re-read Pressman ch. 1-4 notes", "done": True}]}
    response = client.put("/api/v1/lists/list_103", json=body, headers=auth("a"))
    data = response.json()["data"]
    assert response.status_code == 200
    assert data["visibility"] == "network"
    assert data["createdAt"] == "2026-11-04T16:45:00Z"
    assert data["description"] == ""  # PUT replaces the whole list


# --- Item IDs ---------------------------------------------------------------

def test_seed_items_have_ids(client):
    items = client.get("/api/v1/lists/list_101", headers=auth("a")).json()["data"]["items"]
    assert [item["id"] for item in items] == ["item_1", "item_2", "item_3"]


def test_server_numbers_new_items(client):
    first = client.post("/api/v1/lists", json=NEW_LIST, headers=auth("a")).json()["data"]
    second = client.post("/api/v1/lists", json=NEW_LIST, headers=auth("b")).json()["data"]
    assert [item["id"] for item in first["items"]] == ["item_1001", "item_1002"]
    assert [item["id"] for item in second["items"]] == ["item_1003", "item_1004"]


def test_ids_sent_on_create_are_replaced(client):
    body = {"title": "Copied list", "items": [{"id": "item_1", "text": "Atomic Habits"}]}
    data = client.post("/api/v1/lists", json=body, headers=auth("b")).json()["data"]
    assert data["items"][0]["id"] == "item_1001"
    # The seed item keeps its ID in its own list.
    assert client.get("/api/v1/lists/list_101", headers=auth("a")).json()["data"]["items"][0]["id"] == "item_1"


def test_put_keeps_ids_that_are_sent_back(client):
    # list_103 has item_6 ("Prepare for SE midterm") and item_7 ("Email Kamran the lab report").
    body = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_7", "text": "Email Kamran the lab report", "done": True},
                      {"text": "Book a study room"},
                      {"id": "item_6", "text": "Prepare for the SE midterm"}]}
    response = client.put("/api/v1/lists/list_103", json=body, headers=auth("a"))
    items = response.json()["data"]["items"]
    assert response.status_code == 200
    assert [(item["id"], item["text"], item["done"]) for item in items] == [
        ("item_7", "Email Kamran the lab report", True),
        ("item_1001", "Book a study room", False),
        ("item_6", "Prepare for the SE midterm", False)]
    assert client.get("/api/v1/lists/list_103", headers=auth("a")).json()["data"]["items"] == items


def test_put_drops_items_that_are_left_out(client):
    body = {"title": "SE midterm prep", "visibility": "personal", "items": [{"id": "item_6", "text": "Midterm"}]}
    items = client.put("/api/v1/lists/list_103", json=body, headers=auth("a")).json()["data"]["items"]
    assert [item["id"] for item in items] == ["item_6"]


def test_put_gives_new_ids_to_unknown_and_repeated_ids(client):
    # item_1 belongs to list_101, item_999 does not exist, item_6 is sent twice.
    body = {"title": "SE midterm prep", "visibility": "personal",
            "items": [{"id": "item_1", "text": "Borrowed"}, {"id": "item_999", "text": "Made up"},
                      {"id": "item_6", "text": "First"}, {"id": "item_6", "text": "Second"}]}
    items = client.put("/api/v1/lists/list_103", json=body, headers=auth("a")).json()["data"]["items"]
    assert [item["id"] for item in items] == ["item_1001", "item_1002", "item_6", "item_1003"]
    assert client.get("/api/v1/lists/list_101", headers=auth("a")).json()["data"]["items"][0] == {
        "id": "item_1", "text": "Atomic Habits", "done": True, "dueDate": None, "repeatDaily": False,
        "missedOn": []}


def test_delete_list(client):
    response = client.delete("/api/v1/lists/list_105", headers=auth("a"))
    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "List list_105 was deleted.", "data": None}
    assert client.get("/api/v1/lists/list_105", headers=auth("a")).status_code == 404
    assert client.delete("/api/v1/lists/list_105", headers=auth("a")).status_code == 404


# --- Authentication ----------------------------------------------------------

def test_missing_token(client):
    response = client.get("/api/v1/lists")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_invalid_token(client):
    for header in ("Bearer wrong-token", "user-a-token", "Basic abc"):
        response = client.get("/api/v1/lists", headers={"Authorization": header})
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_token_checked_before_anything_else(client):
    response = client.post("/api/v1/lists", content="{broken")
    assert response.status_code == 401


# --- Authorization -----------------------------------------------------------

def test_user_a_can_see_but_not_change_user_b_public_list(client):
    assert client.get("/api/v1/lists/list_201", headers=auth("a")).status_code == 200
    assert client.put("/api/v1/lists/list_201", json={"title": "Mine now", "visibility": "public"},
                      headers=auth("a")).status_code == 403
    assert client.delete("/api/v1/lists/list_201", headers=auth("a")).status_code == 403


def test_user_b_cannot_touch_user_a_personal_list(client):
    for response in (client.get("/api/v1/lists/list_103", headers=auth("b")),
                     client.put("/api/v1/lists/list_103", json={"title": "Mine now", "visibility": "public"},
                                headers=auth("b")),
                     client.delete("/api/v1/lists/list_103", headers=auth("b"))):
        assert response.status_code == 404
        assert response.json()["error"] == {"code": "LIST_NOT_FOUND",
                                            "message": "No list with ID list_103 was found."}


def test_other_users_hidden_list_looks_like_a_missing_list(client):
    other = client.get("/api/v1/lists/list_203", headers=auth("a")).json()["error"]["code"]
    missing = client.get("/api/v1/lists/list_999", headers=auth("a")).json()["error"]["code"]
    assert other == missing == "LIST_NOT_FOUND"


def test_regular_user_cannot_filter_by_another_owner(client):
    response = client.get("/api/v1/lists?ownerId=user-b", headers=auth("a"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert client.get("/api/v1/lists?ownerId=user-a", headers=auth("a")).status_code == 200


def test_admin_can_do_everything(client):
    assert client.get("/api/v1/lists", headers=auth("admin")).json()["meta"]["total"] == 9
    assert client.get("/api/v1/lists?ownerId=user-b", headers=auth("admin")).json()["meta"]["total"] == 3
    assert client.get("/api/v1/lists/list_201", headers=auth("admin")).status_code == 200
    updated = client.put("/api/v1/lists/list_201", json={"title": "Books I loved", "visibility": "network"},
                         headers=auth("admin"))
    assert updated.status_code == 200
    assert updated.json()["data"]["ownerId"] == "user-b"
    assert client.delete("/api/v1/lists/list_203", headers=auth("admin")).status_code == 200


# --- Greeting page -----------------------------------------------------------

def test_greeting_is_html(client):
    response = client.get("/api/v1/greeting")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert "ListMates" in response.text
    assert "API is running" in response.text
    assert "9 lists" in response.text
    assert "{{" not in response.text


def test_home_redirects_to_greeting(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/api/v1/greeting"
