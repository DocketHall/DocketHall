"""The backlog: which to-dos are suggested for a meeting, and what happens when they are used."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.payments import ok, sql
from tests.support.questions import agree


@pytest.fixture()
def todo(admin_client):
    def make(title, **fields):
        backlog = ok(admin_client.post("/api/agendas/backlog", json={"title": title, **fields}), 201)
        return next(i for i in backlog if i["title"] == title)

    return make


def suggested(client, agenda):
    return {i["title"] for i in ok(client.get(f"/api/agendas/backlog/for-agenda/{agenda['id']}"))}


def test_a_meeting_is_offered_what_is_due_by_its_date(admin_client, todo):
    meeting = make_agenda(admin_client, meeting_date="2027-03-15")
    todo("Due that day", target_date="2027-03-15")
    todo("Overdue", target_date="2027-01-01")
    todo("Due later", target_date="2027-03-16")
    todo("No date")
    todo("Every meeting", recurrence="every_agenda")
    todo("Done", target_date="2027-03-01", todo_status="done")
    todo("For this body", target_date="2027-03-01", target_body="City Council")
    todo("For another body", target_date="2027-03-01", target_body="Planning Commission")
    assert suggested(admin_client, meeting) == {"Due that day", "Overdue", "Every meeting", "For this body"}


def test_a_yearly_item_is_offered_to_the_first_meeting_of_its_month(admin_client, todo):
    todo("Every March", recurrence="first_agenda_month", recurrence_month=3)
    first, second = make_agenda(admin_client, meeting_date="2027-03-01"), make_agenda(admin_client, meeting_date="2027-03-15")
    april = make_agenda(admin_client, meeting_date="2027-04-05")
    other_body = make_agenda(admin_client, meeting_date="2027-03-20", body="Planning Commission")
    assert [suggested(admin_client, m) for m in (first, second, april, other_body)] == [{"Every March"}, set(), set(), {"Every March"}]


@pytest.mark.parametrize("month", [None, 0, 13])
def test_a_yearly_item_needs_a_real_month(admin_client, month):
    res = admin_client.post("/api/agendas/backlog", json={"title": "T", "recurrence": "first_agenda_month", "recurrence_month": month})
    assert res.status_code in (400, 422)


def test_an_item_already_used_for_a_meeting_is_not_offered_again(admin_client, todo):
    meeting, item = make_agenda(admin_client), todo("Every meeting", recurrence="every_agenda")
    assert suggested(admin_client, meeting) == {"Every meeting"}
    ok(admin_client.post(f"/api/agendas/backlog/{item['id']}/assign", json={"target_agenda_id": meeting["id"]}))
    assert [i["title"] for i in get_agenda(admin_client, meeting["id"])["items"]] == ["Every meeting"]
    assert suggested(admin_client, meeting) == set()
    assert suggested(admin_client, make_agenda(admin_client)) == {"Every meeting"}  # but it is for the next


def test_a_finalized_meeting_takes_nothing_from_the_backlog(admin_client, todo):
    meeting, item = make_agenda(admin_client, "Z"), todo("Late idea")
    finalize(admin_client, meeting["id"])
    res = admin_client.post(f"/api/agendas/backlog/{item['id']}/assign", json={"target_agenda_id": meeting["id"]})
    assert res.status_code == 400
    assert "Late idea" in [i["title"] for i in ok(admin_client.get("/api/agendas/backlog"))]


def test_finishing_an_item_records_when_and_reopening_clears_it(admin_client, todo):
    url = f"/api/agendas/backlog/{todo('Once')['id']}"

    def change(**fields):
        return next(i for i in ok(admin_client.patch(url, json=fields)) if i["title"] == "Once")

    done = change(todo_status="done")
    assert done["todo_status"] == "done" and done["completed_at"]
    assert not change(todo_status="open")["completed_at"]


@pytest.mark.parametrize(("repeat", "due", "following"), [
    ("monthly", "2027-01-31", "2027-02-28"), ("quarterly", "2027-01-15", "2027-04-15"), ("yearly", "2028-02-29", "2029-02-28")])
def test_finishing_a_repeating_item_moves_it_to_its_next_date(admin_client, todo, monkeypatch, repeat, due, following):
    item = todo("Report", recurrence=repeat, target_date=due)
    after = ok(admin_client.patch(f"/api/agendas/backlog/{item['id']}", json={"todo_status": "done", "advance_recurring": True}))
    now = next(i for i in after if i["title"] == "Report")
    assert (now["todo_status"], now["target_date"]) == ("open", following)


@pytest.mark.parametrize(("due", "meeting_date", "following"), [
    ("2027-03-01", "2027-03-09", "2027-04-01"),
    ("2027-01-15", "2027-03-15", "2027-04-15"),
    (None, "2027-03-09", "2027-04-09"),
])
def test_a_repeating_item_put_on_an_agenda_keeps_its_day_of_the_month(admin_client, todo, due, meeting_date, following):
    item = todo("Report", recurrence="monthly", **({"target_date": due} if due else {}))
    meeting = make_agenda(admin_client, meeting_date=meeting_date)
    after = ok(admin_client.post(f"/api/agendas/backlog/{item['id']}/assign", json={"target_agenda_id": meeting["id"]}))
    assert next(i for i in after if i["id"] == item["id"])["target_date"] == following


def test_an_item_moved_back_to_the_backlog_keeps_its_due_date(admin_client, todo):
    meeting, item = make_agenda(admin_client), todo("Once", target_date="2027-02-01")
    url = f"/api/agendas/{meeting['id']}/items/{item['id']}/move-to-backlog"

    def round_trip(**body):
        ok(admin_client.post(f"/api/agendas/backlog/{item['id']}/assign", json={"target_agenda_id": meeting["id"]}))
        ok(admin_client.post(url, json=body))
        return next(i for i in ok(admin_client.get("/api/agendas/backlog")) if i["id"] == item["id"])["target_date"]

    assert round_trip() == "2027-02-01"
    assert round_trip(target_date="2027-06-01") == "2027-06-01"


def test_an_item_on_an_agenda_is_not_deleted_as_if_it_were_in_the_backlog(admin_client):
    item = make_agenda(admin_client, "Paving")["items"][0]["id"]
    assert agree(admin_client, "DELETE", f"/api/agendas/backlog/{item}").status_code == 404
    assert sql("SELECT title FROM agenda_items WHERE id = %s", item)[0] == "Paving"
