"""Who can see, change and delete a list, and group lists (app/visibility.py)."""
import pytest
from conftest import auth

from app.models import Follow, Group, TodoList
from app.visibility import can_view

LISTS = "/api/v1/lists"
PUBLIC, NETWORK, PERSONAL = "list_201", "list_202", "list_203"  # user B's seed lists
MISSING_GROUP = "0123456789abcdef01234567"
BODY = {"title": "Changed title", "visibility": "personal"}


def follow(client, follower="user-a", following="user-b", status="accepted"):
    async def save():
        await Follow(followerId=follower, followingId=following, status=status).insert()
    client.portal.call(save)


def make_group(client, leader="user-b", members=("user-b",)) -> str:
    async def save():
        group = Group(name="Study group", leaderId=leader, memberIds=list(members))
        await group.insert()
        return str(group.id)
    return client.portal.call(save)


def set_members(client, members):
    """Change the members of the only group."""
    async def save():
        group = await Group.find_one({})
        group.memberIds = list(members)
        await group.save()
    client.portal.call(save)


def post_group_list(client, group_id, who="b"):
    return client.post(LISTS, json={"title": "Team tasks", "visibility": "group", "groupId": group_id},
                       headers=auth(who))


def get(client, list_id, who="a"):
    return client.get(f"{LISTS}/{list_id}", headers=auth(who))


def put(client, list_id, body=BODY, who="a"):
    return client.put(f"{LISTS}/{list_id}", json=body, headers=auth(who))


def delete(client, list_id, who="a"):
    return client.delete(f"{LISTS}/{list_id}", headers=auth(who))


def assert_hidden(client, list_id, who="a"):
    for response in (get(client, list_id, who), put(client, list_id, who=who), delete(client, list_id, who)):
        assert response.status_code == 404
        assert response.json()["error"] == {"code": "LIST_NOT_FOUND",
                                            "message": f"No list with ID {list_id} was found."}


def assert_read_only(client, list_id, who="a"):
    before = get(client, list_id, who)
    assert before.status_code == 200
    for response in (put(client, list_id, who=who), delete(client, list_id, who)):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"
    assert get(client, list_id, who).json() == before.json()


def assert_group_error(response):
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert [detail["field"] for detail in response.json()["error"]["details"]] == ["groupId"]


# --- Seeing a list -----------------------------------------------------------

def test_public_list_is_read_only_for_everyone(client):
    assert_read_only(client, PUBLIC)


def test_personal_list_is_hidden_even_from_followers(client):
    assert_hidden(client, PERSONAL)
    follow(client)
    assert_hidden(client, PERSONAL)


def test_network_list_for_an_accepted_follower(client):
    follow(client)
    assert_read_only(client, NETWORK)


def test_network_list_is_hidden_from_strangers(client):
    assert_hidden(client, NETWORK)


def test_network_list_is_hidden_while_the_request_is_pending(client):
    follow(client, status="pending")
    assert_hidden(client, NETWORK)


def test_being_followed_by_the_owner_is_not_enough(client):
    follow(client, follower="user-b", following="user-a")
    assert_hidden(client, NETWORK)


def test_following_someone_else_is_not_enough(client):
    follow(client, following="user-c")
    assert_hidden(client, NETWORK)


def test_group_list_for_a_member(client):
    list_id = post_group_list(client, make_group(client, members=["user-b", "user-a"])).json()["data"]["id"]
    assert_read_only(client, list_id)


def test_group_list_for_a_leader_missing_from_member_ids(client):
    list_id = post_group_list(client, make_group(client, leader="user-a")).json()["data"]["id"]
    assert_read_only(client, list_id)


def test_group_list_is_hidden_from_others_even_followers(client):
    list_id = post_group_list(client, make_group(client)).json()["data"]["id"]
    follow(client)
    assert_hidden(client, list_id)


def test_member_of_another_group_cannot_see_it(client):
    list_id = post_group_list(client, make_group(client)).json()["data"]["id"]
    make_group(client, leader="user-a", members=["user-a"])
    assert_hidden(client, list_id)


def test_leaving_the_group_hides_the_list(client):
    list_id = post_group_list(client, make_group(client, members=["user-b", "user-a"])).json()["data"]["id"]
    set_members(client, ["user-b"])
    assert_hidden(client, list_id)


def test_owner_still_sees_the_list_after_leaving_the_group(client):
    group_id = make_group(client, leader="user-a", members=["user-a", "user-b"])
    list_id = post_group_list(client, group_id).json()["data"]["id"]
    set_members(client, ["user-a"])
    assert get(client, list_id, "b").status_code == 200
    # They can no longer save it in that group, but they can take it back.
    assert_group_error(put(client, list_id, {"title": "Team tasks", "visibility": "group",
                                             "groupId": group_id}, who="b"))
    assert put(client, list_id, who="b").status_code == 200
    assert_hidden(client, list_id)


def test_group_list_without_a_group_is_hidden(client):
    async def save():
        await TodoList(id="list_900", ownerId="user-b", title="Broken", visibility="group").insert()
    client.portal.call(save)
    assert_hidden(client, "list_900")


def test_unknown_visibility_is_hidden(client):
    lst = {"ownerId": "user-b", "visibility": "something-new", "groupId": None}
    assert client.portal.call(can_view, {"id": "user-a", "role": "user"}, lst) is False


def test_missing_token_comes_first(client):
    for list_id in (PUBLIC, PERSONAL):
        assert client.get(f"{LISTS}/{list_id}").status_code == 401


@pytest.mark.parametrize("list_id", [PUBLIC, NETWORK, PERSONAL])
def test_owner_and_admin_can_see_and_change(client, list_id):
    for who in ("b", "admin"):
        assert get(client, list_id, who).status_code == 200
        response = put(client, list_id, who=who)
        assert response.status_code == 200
        assert response.json()["data"]["ownerId"] == "user-b"


@pytest.mark.parametrize("who", ["b", "admin"])
@pytest.mark.parametrize("list_id", [PUBLIC, NETWORK, PERSONAL])
def test_owner_and_admin_can_delete(client, list_id, who):
    assert delete(client, list_id, who).status_code == 200
    assert get(client, list_id, "b").status_code == 404


def test_owner_and_admin_can_change_a_group_list(client):
    group_id = make_group(client)
    list_id = post_group_list(client, group_id).json()["data"]["id"]
    body = {"title": "Renamed", "visibility": "group", "groupId": group_id}
    for who in ("b", "admin"):  # the admin is not in the group: the owner's membership counts
        response = put(client, list_id, body, who)
        assert response.status_code == 200
        assert response.json()["data"]["groupId"] == group_id
    assert delete(client, list_id, "admin").status_code == 200


def test_my_lists_stays_my_lists(client):
    follow(client)
    post_group_list(client, make_group(client, members=["user-b", "user-a"]))
    body = client.get(LISTS, headers=auth("a")).json()
    assert body["meta"]["total"] == 6
    assert {lst["ownerId"] for lst in body["data"]} == {"user-a"}


# --- Group lists: POST and PUT -----------------------------------------------

def test_create_group_list(client):
    group_id = make_group(client)
    response = post_group_list(client, group_id)
    assert response.status_code == 201
    data = response.json()["data"]
    assert (data["visibility"], data["groupId"]) == ("group", group_id)
    assert get(client, data["id"], "b").json()["data"] == data
    found = client.get(f"{LISTS}?visibility=group", headers=auth("b")).json()
    assert [lst["id"] for lst in found["data"]] == [data["id"]]


def test_plain_member_can_create_group_list(client):
    group_id = make_group(client, members=["user-b", "user-a"])
    assert post_group_list(client, group_id, who="a").status_code == 201


def test_group_the_user_is_not_in_looks_like_a_missing_group(client):
    foreign = post_group_list(client, make_group(client), who="a")
    missing = post_group_list(client, MISSING_GROUP, who="a")
    assert_group_error(foreign)
    assert foreign.json() == missing.json()


@pytest.mark.parametrize("group_id", [None, "", "abc", 5, [], MISSING_GROUP + "\n", MISSING_GROUP.upper()])
def test_group_id_must_look_like_an_id(client, group_id):
    assert_group_error(post_group_list(client, group_id))


def test_group_id_is_required_for_group_lists(client):
    body = {"title": "Team tasks", "visibility": "group"}
    assert_group_error(client.post(LISTS, json=body, headers=auth("b")))
    assert_group_error(put(client, PERSONAL, body, who="b"))


@pytest.mark.parametrize("visibility", ["personal", "network", "public"])
def test_group_id_only_with_group_visibility(client, visibility):
    body = {"title": "Team tasks", "visibility": visibility, "groupId": make_group(client)}
    assert_group_error(client.post(LISTS, json=body, headers=auth("b")))
    assert_group_error(put(client, PERSONAL, body, who="b"))
    assert put(client, PERSONAL, {**body, "groupId": None}, who="b").status_code == 200


def test_moving_a_list_into_and_out_of_a_group(client):
    group_id = make_group(client, members=["user-b", "user-a"])
    assert_hidden(client, PERSONAL)
    moved = put(client, PERSONAL, {"title": "Thesis", "visibility": "group", "groupId": group_id}, who="b")
    assert moved.json()["data"]["groupId"] == group_id
    assert get(client, PERSONAL).status_code == 200
    back = put(client, PERSONAL, {"title": "Thesis", "visibility": "personal"}, who="b")
    assert back.json()["data"]["groupId"] is None
    assert_hidden(client, PERSONAL)


def test_owner_cannot_move_a_list_into_a_foreign_group(client):
    group_id = make_group(client, leader="user-a", members=["user-a"])
    body = {"title": "Thesis", "visibility": "group", "groupId": group_id}
    assert_group_error(put(client, PERSONAL, body, who="b"))
    assert_group_error(put(client, PERSONAL, body, who="admin"))
    assert get(client, PERSONAL, "b").json()["data"]["visibility"] == "personal"


def test_group_lists_do_not_count_as_public(client):
    group_id = make_group(client, members=["user-b", "user-a"])
    assert post_group_list(client, group_id, who="a").status_code == 201  # A already has 4 public lists
    response = put(client, "list_301", {"title": "Team tasks", "visibility": "public"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PUBLIC_LIST_LIMIT_REACHED"
