"""PUT /lists/order and PUT /lists/{id}/items/order."""
import pytest
from conftest import auth

LISTS = "/api/v1/lists"
NEW_ORDER = ["list_104", "list_106", "list_101", "list_103", "list_102", "list_105"]


def ids(response) -> list[str]:
    return [entry["id"] for entry in response.json()["data"]]


def item_ids(response) -> list[str]:
    return [item["id"] for item in response.json()["data"]["items"]]


def put_lists(client, list_ids, who="a"):
    return client.put(f"{LISTS}/order", json={"listIds": list_ids}, headers=auth(who))


def put_items(client, ids_sent, list_id="list_101", who="a"):
    return client.put(f"{LISTS}/{list_id}/items/order", json={"itemIds": ids_sent}, headers=auth(who))


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == code


# --- Lists -------------------------------------------------------------------

def test_reorder_lists(client):
    before = {lst["id"]: lst for lst in client.get(LISTS, headers=auth("a")).json()["data"]}
    response = put_lists(client, NEW_ORDER)
    assert response.status_code == 200
    assert response.json()["message"] == "List order saved."
    assert ids(response) == NEW_ORDER
    after = client.get(LISTS, headers=auth("a"))
    assert ids(after) == NEW_ORDER
    assert {lst["id"]: lst for lst in after.json()["data"]} == before  # only the order changed


def test_list_order_works_with_paging_and_filter(client):
    put_lists(client, NEW_ORDER)
    assert ids(client.get(f"{LISTS}?page=2&perPage=2", headers=auth("a"))) == ["list_101", "list_103"]
    public = client.get(f"{LISTS}?visibility=public", headers=auth("a"))
    assert ids(public) == ["list_104", "list_106", "list_101", "list_105"]


def test_new_list_goes_last_before_and_after_reordering(client):
    client.post(LISTS, json={"title": "First new"}, headers=auth("a"))
    assert ids(client.get(LISTS, headers=auth("a")))[-1] == "list_301"
    put_lists(client, ["list_301"] + NEW_ORDER)
    client.post(LISTS, json={"title": "Second new"}, headers=auth("a"))
    assert ids(client.get(LISTS, headers=auth("a"))) == ["list_301"] + NEW_ORDER + ["list_302"]


def test_replacing_a_list_keeps_its_place(client):
    put_lists(client, NEW_ORDER)
    client.put(f"{LISTS}/list_104", json={"title": "Renamed", "visibility": "personal"}, headers=auth("a"))
    assert ids(client.get(LISTS, headers=auth("a"))) == NEW_ORDER


def test_reordering_does_not_affect_other_users_or_the_admin_view(client):
    others = ids(client.get(LISTS, headers=auth("b")))
    everyone = ids(client.get(LISTS, headers=auth("admin")))
    put_lists(client, NEW_ORDER)
    assert ids(client.get(LISTS, headers=auth("b"))) == others
    assert ids(client.get(LISTS, headers=auth("admin"))) == everyone
    assert ids(client.get(f"{LISTS}?ownerId=user-a", headers=auth("admin"))) == NEW_ORDER


def test_empty_order_for_a_user_without_lists(client):
    response = put_lists(client, [], who="admin")
    assert response.status_code == 200
    assert response.json()["data"] == []


@pytest.mark.parametrize("sent", [
    NEW_ORDER[:-1],                 # one missing
    [],
    NEW_ORDER + ["list_101"],       # one repeated
    NEW_ORDER[:-1] + ["list_101"],  # repeated instead of another
    NEW_ORDER + ["list_201"],       # user B's list
    NEW_ORDER[:-1] + ["list_999"],  # does not exist
    "list_101", None, [1, 2], [["list_101"]],
])
def test_list_ids_must_be_exactly_the_callers_lists(client, sent):
    before = ids(client.get(LISTS, headers=auth("a")))
    response = put_lists(client, sent)
    assert_error(response, 400, "VALIDATION_ERROR")
    assert [detail["field"] for detail in response.json()["error"]["details"]] == ["listIds"]
    assert ids(client.get(LISTS, headers=auth("a"))) == before


def test_foreign_and_missing_list_look_the_same(client):
    foreign = put_lists(client, NEW_ORDER + ["list_201"]).json()
    missing = put_lists(client, NEW_ORDER + ["list_999"]).json()
    assert foreign == missing


def test_list_order_auth_and_body(client):
    assert_error(client.put(f"{LISTS}/order", content="{broken"), 401, "AUTH_REQUIRED")
    assert_error(client.put(f"{LISTS}/order", content="{broken", headers=auth("a")), 400, "INVALID_JSON")
    response = client.put(f"{LISTS}/order", json={"listIds": NEW_ORDER, "extra": 1}, headers=auth("a"))
    assert_error(response, 400, "VALIDATION_ERROR")
    assert response.json()["error"]["details"] == [{"field": "extra", "message": "Unknown field."}]


# --- Items -------------------------------------------------------------------

def test_reorder_items(client):
    before = client.get(f"{LISTS}/list_101", headers=auth("a")).json()["data"]["items"]
    order = ["item_3", "item_1", "item_2"]
    response = put_items(client, order)
    assert response.status_code == 200
    assert response.json()["message"] == "Item order saved."
    assert item_ids(response) == order
    after = client.get(f"{LISTS}/list_101", headers=auth("a"))
    assert item_ids(after) == order
    assert sorted(after.json()["data"]["items"], key=lambda item: item["id"]) == before
    in_lists = client.get(LISTS, headers=auth("a")).json()["data"][0]
    assert [item["id"] for item in in_lists["items"]] == order


def test_replacing_a_list_sets_the_item_order_again(client):
    put_items(client, ["item_3", "item_1", "item_2"])
    body = {"title": "Books to read", "visibility": "public",
            "items": [{"id": "item_2", "text": "Two"}, {"id": "item_3", "text": "Three"}, {"text": "New"}]}
    client.put(f"{LISTS}/list_101", json=body, headers=auth("a"))
    assert item_ids(client.get(f"{LISTS}/list_101", headers=auth("a"))) == ["item_2", "item_3", "item_1001"]


def test_empty_order_for_a_list_without_items(client):
    client.post(LISTS, json={"title": "Empty list"}, headers=auth("a"))
    assert put_items(client, [], "list_301").status_code == 200


@pytest.mark.parametrize("sent", [
    ["item_1", "item_2"],
    [],
    ["item_1", "item_2", "item_3", "item_3"],
    ["item_1", "item_2", "item_2"],
    ["item_1", "item_2", "item_6"],  # item of another list
    "item_1", None, [1, 2, 3], [{"id": "item_1"}],
])
def test_item_ids_must_be_exactly_the_lists_items(client, sent):
    response = put_items(client, sent)
    assert_error(response, 400, "VALIDATION_ERROR")
    assert [detail["field"] for detail in response.json()["error"]["details"]] == ["itemIds"]
    assert item_ids(client.get(f"{LISTS}/list_101", headers=auth("a"))) == ["item_1", "item_2", "item_3"]


def test_only_the_owner_reorders_items(client):
    order = ["item_3", "item_1", "item_2"]
    assert_error(put_items(client, order, who="b"), 403, "FORBIDDEN")  # public: B can see it
    assert_error(put_items(client, ["item_7", "item_6"], "list_103", who="b"), 404, "LIST_NOT_FOUND")  # personal
    assert_error(put_items(client, order, "list_999"), 404, "LIST_NOT_FOUND")
    assert_error(put_items(client, order, who="admin"), 403, "FORBIDDEN")
    assert item_ids(client.get(f"{LISTS}/list_101", headers=auth("a"))) == ["item_1", "item_2", "item_3"]


def test_item_order_check_order(client):
    """401, then 400 for the ID format, then 404/403, then 400 for the body."""
    url = f"{LISTS}/list_101/items/order"
    assert_error(client.put(url, content="{broken"), 401, "AUTH_REQUIRED")
    assert_error(client.put(f"{LISTS}/abc/items/order", content="{broken", headers=auth("a")),
                 400, "VALIDATION_ERROR")
    assert_error(client.put(url, content="{broken", headers=auth("b")), 403, "FORBIDDEN")
    assert_error(client.put(f"{LISTS}/list_103/items/order", content="{broken", headers=auth("b")),
                 404, "LIST_NOT_FOUND")
    assert_error(client.put(url, content="{broken", headers=auth("admin")), 403, "FORBIDDEN")
    assert_error(client.put(url, content="{broken", headers=auth("a")), 400, "INVALID_JSON")
