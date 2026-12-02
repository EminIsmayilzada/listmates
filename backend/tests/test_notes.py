"""A list's notes (the BlockNote editor document): PUT /lists/{id}/notes and the notes field."""
from conftest import auth

LISTS = "/api/v1/lists"

NOTES = [
    {"id": "b1", "type": "heading", "props": {"level": 2},
     "content": [{"type": "text", "text": "Packing", "styles": {}}], "children": []},
    {"id": "b2", "type": "checkListItem", "props": {"checked": False},
     "content": [{"type": "text", "text": "Warm jacket", "styles": {"bold": True}}], "children": []},
]


def put_notes(client, notes=NOTES, list_id="list_105", who="a", body=None):
    return client.put(f"{LISTS}/{list_id}/notes", json={"notes": notes} if body is None else body,
                      headers=auth(who))


def get_list(client, list_id="list_105", who="a") -> dict:
    return client.get(f"{LISTS}/{list_id}", headers=auth(who)).json()["data"]


def error(response, status, code) -> dict:
    assert response.status_code == status
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == code
    return body["error"]


def test_lists_start_with_empty_notes(client):
    assert get_list(client)["notes"] == []
    assert all(lst["notes"] == [] for lst in client.get(LISTS, headers=auth("a")).json()["data"])


def test_save_notes(client):
    before = get_list(client)
    response = put_notes(client)
    assert response.status_code == 200
    assert response.json()["message"] == "Notes saved."
    data = response.json()["data"]
    assert data["notes"] == NOTES
    assert data["items"] == before["items"]  # tasks are not touched
    assert data["updatedAt"] >= before["updatedAt"]
    assert get_list(client)["notes"] == NOTES


def test_notes_can_be_cleared(client):
    put_notes(client)
    assert put_notes(client, notes=[]).json()["data"]["notes"] == []


def test_admin_can_save_anyones_notes(client):
    assert put_notes(client, who="admin").status_code == 200


def test_viewer_who_is_not_the_owner_gets_403(client):
    # list_101 is user-a's Public list, so user-b can see it but not edit it
    error(put_notes(client, list_id="list_101", who="b"), 403, "FORBIDDEN")
    assert get_list(client, "list_101")["notes"] == []


def test_others_personal_list_is_404_even_with_a_bad_body(client):
    error(put_notes(client, list_id="list_103", who="b", body={"notes": "not blocks"}), 404, "LIST_NOT_FOUND")


def test_notes_need_sign_in(client):
    response = client.put(f"{LISTS}/list_105/notes", json={"notes": []})
    error(response, 401, "AUTH_REQUIRED")


def test_bad_list_id(client):
    error(put_notes(client, list_id="105"), 400, "VALIDATION_ERROR")


def test_unknown_list(client):
    error(put_notes(client, list_id="list_999"), 404, "LIST_NOT_FOUND")


def test_notes_body_validation(client):
    assert error(put_notes(client, body={}), 400, "VALIDATION_ERROR")["details"] == [
        {"field": "notes", "message": "notes is required."}]
    assert error(put_notes(client, body={"notes": "hello"}), 400, "VALIDATION_ERROR")["details"] == [
        {"field": "notes", "message": "notes must be an array of editor blocks."}]
    assert error(put_notes(client, body={"notes": [{"type": "paragraph"}, "text"]}), 400,
                 "VALIDATION_ERROR")["details"][0]["field"] == "notes"
    details = error(put_notes(client, body={"notes": [], "title": "x"}), 400, "VALIDATION_ERROR")["details"]
    assert details == [{"field": "title", "message": "Unknown field."}]


def test_notes_size_limit(client):
    big = [{"type": "paragraph", "content": [{"type": "text", "text": "x" * 101_000, "styles": {}}]}]
    details = error(put_notes(client, notes=big), 400, "VALIDATION_ERROR")["details"]
    assert details == [{"field": "notes", "message": "The notes are too long (at most 100 KB)."}]


def test_notes_body_must_be_json(client):
    response = client.put(f"{LISTS}/list_105/notes", content=b"{not json", headers=auth("a"))
    error(response, 400, "INVALID_JSON")


# --- The notes field on POST and PUT /lists ----------------------------------

def test_create_a_list_with_notes(client):
    response = client.post(LISTS, json={"title": "Trip notes", "notes": NOTES}, headers=auth("a"))
    assert response.status_code == 201
    assert response.json()["data"]["notes"] == NOTES


def test_create_rejects_bad_notes(client):
    response = client.post(LISTS, json={"title": "Trip notes", "notes": {"a": 1}}, headers=auth("a"))
    assert error(response, 400, "VALIDATION_ERROR")["details"] == [
        {"field": "notes", "message": "notes must be an array of editor blocks."}]


def test_put_without_notes_keeps_them(client):
    """Renaming a list from My lists sends no notes; they must not be wiped."""
    put_notes(client)
    current = get_list(client)
    body = {"title": "Weekend in Sheki!", "description": current["description"],
            "visibility": current["visibility"], "items": current["items"]}
    response = client.put(f"{LISTS}/list_105", json=body, headers=auth("a"))
    assert response.status_code == 200
    assert response.json()["data"]["title"] == "Weekend in Sheki!"
    assert response.json()["data"]["notes"] == NOTES


def test_put_with_notes_replaces_them(client):
    put_notes(client)
    current = get_list(client)
    body = {"title": current["title"], "visibility": current["visibility"], "items": current["items"],
            "notes": NOTES[:1]}
    assert client.put(f"{LISTS}/list_105", json=body, headers=auth("a")).json()["data"]["notes"] == NOTES[:1]


def test_other_users_can_read_notes_of_lists_they_can_see(client):
    put_notes(client, list_id="list_101")
    assert get_list(client, "list_101", who="b")["notes"] == NOTES
