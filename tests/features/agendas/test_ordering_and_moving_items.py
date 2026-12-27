"""Putting agenda items in order, and moving or copying them to another meeting."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.payments import ok
from tests.support.questions import agree


def titles(client, agenda):
    return [i["title"] for i in sorted(get_agenda(client, agenda["id"])["items"], key=lambda i: i["position"])]


@pytest.fixture()
def meeting(admin_client):
    return make_agenda(admin_client, "A", "B", "C")


@pytest.mark.parametrize(("item", "change", "order"), [
    (2, {"direction": "up"}, "ACB"), (0, {"direction": "down"}, "BAC"),
    (0, {"direction": "up"}, "ABC"), (2, {"direction": "down"}, "ABC"),  # already at the end
    (2, {"position": 1}, "CAB"), (0, {"position": 2}, "BAC"), (0, {"position": 99}, "BCA"),
])
def test_an_item_can_be_moved_within_its_agenda(admin_client, meeting, item, change, order):
    ok(admin_client.patch(f"/api/agendas/{meeting['id']}/items/{meeting['items'][item]['id']}", json=change))
    assert titles(admin_client, meeting) == list(order)
    assert sorted(i["position"] for i in get_agenda(admin_client, meeting["id"])["items"]) == [1, 2, 3]


def test_a_new_order_must_name_every_item_once(admin_client, meeting):
    a, b, c = (i["id"] for i in meeting["items"])
    other = make_agenda(admin_client, "Elsewhere")["items"][0]["id"]
    url = f"/api/agendas/{meeting['id']}/items/reorder"
    for wrong in ([a, b], [a, b, b], [a, b, other], [a, b, c, other]):
        assert admin_client.post(url, json={"item_ids": wrong}).status_code == 400, wrong
    assert titles(admin_client, meeting) == ["A", "B", "C"]
    ok(admin_client.post(url, json={"item_ids": [c, a, b]}))
    assert titles(admin_client, meeting) == ["C", "A", "B"]


@pytest.mark.parametrize("copy", [True, False])
def test_an_item_goes_to_the_end_of_the_other_meeting_with_its_files(admin_client, meeting, copy):
    target, item = make_agenda(admin_client, "Z"), meeting["items"][1]
    ok(admin_client.post(f"/api/agendas/{meeting['id']}/items/{item['id']}/documents",
                         files={"file": ("plan.txt", b"The plan", "text/plain")}), 201)
    ok(admin_client.post(f"/api/agendas/{meeting['id']}/items/{item['id']}/move", json={"target_agenda_id": target["id"], "copy": copy}))
    assert titles(admin_client, target) == ["Z", "B"]
    assert titles(admin_client, meeting) == (["A", "B", "C"] if copy else ["A", "C"])
    arrived = get_agenda(admin_client, target["id"])["items"][-1]
    if copy:  # deleting the original leaves the copy whole
        assert agree(admin_client, "DELETE", f"/api/agendas/{meeting['id']}/items/{item['id']}").status_code == 200
    file = admin_client.get(f"/api/agendas/{target['id']}/documents/{arrived['documents'][0]['id']}/download")
    assert file.status_code == 200 and file.content == b"The plan"


@pytest.mark.parametrize("copy", [True, False])
def test_a_section_goes_to_the_other_meeting_as_a_whole(admin_client, copy):
    source, target = make_agenda(admin_client, "A", "B"), make_agenda(admin_client, "Z")
    ok(admin_client.post(f"/api/agendas/{source['id']}/items", json={"title": "Stays", "section": "Consent"}), 201)
    url, wish = f"/api/agendas/{source['id']}/sections/move", {"section": "New Business", "target_agenda_id": target["id"], "copy": copy}
    ok(admin_client.post(url, json=wish))
    assert titles(admin_client, target) == ["Z", "A", "B"]
    assert sorted(i["position"] for i in get_agenda(admin_client, target["id"])["items"]) == [1, 2, 3]
    assert titles(admin_client, source) == (["A", "B", "Stays"] if copy else ["Stays"])
    assert admin_client.post(url, json={**wish, "section": "Nothing here"}).status_code == 404


@pytest.mark.parametrize("copy", [True, False])
def test_nothing_goes_to_a_finalized_missing_or_the_same_meeting(admin_client, meeting, copy):
    closed = make_agenda(admin_client, "Z")
    finalize(admin_client, closed["id"])
    item = meeting["items"][0]["id"]
    for target, answer in ((closed["id"], 400), (999999, 404), (meeting["id"], 400)):
        for path, extra in ((f"items/{item}/move", {}), ("sections/move", {"section": "New Business"})):
            res = admin_client.post(f"/api/agendas/{meeting['id']}/{path}", json={"target_agenda_id": target, "copy": copy, **extra})
            assert res.status_code == answer, (path, target, res.text)
    assert titles(admin_client, meeting) == ["A", "B", "C"] and titles(admin_client, closed) == ["Z"]
