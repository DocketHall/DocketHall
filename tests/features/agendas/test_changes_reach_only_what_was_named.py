
"""A change or a look-up reaches the meeting, item or template it names, and no other."""

import pytest

from app.values.civic_time import city_today
from app.db import pool
from tests.support.accounts import make_user, sign_in
from tests.support.agendas import COMING, finalize, get_agenda, make_agenda
from tests.support.mailbox import working_mail
from tests.support.payments import ok, sql

URL = "/api/agendas"


def test_using_a_recurring_item_moves_only_its_own_due_date(admin_client):
    def add(title, **fields):
        listed = ok(admin_client.post(f"{URL}/backlog", json={"title": title, **fields}), 201)
        return next(i for i in listed if i["title"] == title)["id"]

    monthly = add("Water report", recurrence="monthly", target_date="2027-03-01")
    other = add("Salt order", target_date="2027-06-15")
    meeting = make_agenda(admin_client, meeting_date="2027-03-01")
    ok(admin_client.post(f"{URL}/backlog/{monthly}/assign", json={"target_agenda_id": meeting["id"]}))
    assert sql("SELECT target_date::text FROM agenda_items WHERE id = %s", other) == ("2027-06-15",)


def test_moving_an_item_to_the_backlog_leaves_the_others_on_the_agenda(admin_client):
    agenda = make_agenda(admin_client, "Paving", "Parks")
    other = make_agenda(admin_client, "Salt")
    ok(admin_client.post(f"{URL}/{agenda['id']}/items/{agenda['items'][0]['id']}/move-to-backlog"))
    assert [i["title"] for i in get_agenda(admin_client, agenda["id"])["items"]] == ["Parks"]
    assert [i["title"] for i in get_agenda(admin_client, other["id"])["items"]] == ["Salt"]


def test_the_email_about_an_accepted_proposal_names_the_meeting_it_is_on(admin_client, monkeypatch):
    waiting = working_mail(monkeypatch)
    make_agenda(admin_client, title="Winter meeting", meeting_date="2027-01-05")
    meeting = make_agenda(admin_client, title="Spring meeting", meeting_date="2027-04-06")
    member = make_user("council_member", email="member@example.com")
    sql("""UPDATE users SET permissions = '["agendas.submit"]'::jsonb WHERE id = %s RETURNING id""", member["id"])
    proposal = ok(sign_in(member["username"]).post(f"{URL}/council/submissions", json={"title": "Crosswalk"}), 201)["id"]
    ok(admin_client.post(f"{URL}/council/submissions/{proposal}/accept", json={"agenda_id": meeting["id"]}))
    [body] = [b for _, subject, b in waiting() if "Proposal Accepted" in subject]
    assert "Spring meeting (City Council, 6 Apr 2027)" in body


def test_a_proposal_may_ask_for_a_meeting_today(admin_client):
    with pool.connection() as conn:
        today = city_today(conn).isoformat()
    ok(admin_client.post(f"{URL}/council/submissions", json={"title": "Crosswalk", "target_date": today}), 201)


def test_signing_up_to_speak_at_one_meeting_does_not_bar_the_next(admin_client, anon_client):
    meetings = [make_agenda(admin_client, "Paving", meeting_date=COMING)["id"] for _ in range(2)]
    for meeting in meetings:
        finalize(admin_client, meeting)
    for meeting in meetings:
        ok(anon_client.post(f"{URL}/public/{meeting}/speakers", json={"speaker_name": "Pat Doe", "email": "pat@example.com"}), 201)


@pytest.mark.parametrize("over", ["completed", "skipped", "cancelled"])
def test_a_speaker_whose_turn_is_over_may_sign_up_again(admin_client, anon_client, over):
    meeting = make_agenda(admin_client, "Paving", meeting_date=COMING)["id"]
    finalize(admin_client, meeting)

    def sign_up():
        return anon_client.post(f"{URL}/public/{meeting}/speakers", json={"speaker_name": "Pat Doe", "email": "pat@example.com"})

    ok(sign_up(), 201)
    assert sign_up().status_code == 409
    sql("UPDATE agenda_speakers SET status = %s WHERE agenda_id = %s RETURNING id", over, meeting)
    ok(sign_up(), 201)


def test_a_document_template_does_not_clash_with_its_own_name(admin_client):
    made = ok(admin_client.post(f"{URL}/doc-templates", json={"name": "Street closing", "body_template": "A"}), 201)["id"]
    renamed = ok(admin_client.patch(f"{URL}/doc-templates/{made}", json={"name": "STREET CLOSING"}))
    assert (renamed["name"], renamed["body_template"]) == ("STREET CLOSING", "A")
    other = ok(admin_client.post(f"{URL}/doc-templates", json={"name": "Parade", "body_template": "B"}), 201)["id"]
    assert admin_client.patch(f"{URL}/doc-templates/{other}", json={"name": "Street Closing"}).status_code == 409
    listed = {t["id"]: t["name"] for t in ok(admin_client.get(f"{URL}/doc-templates"))}
    assert (listed[made], listed[other]) == ("STREET CLOSING", "Parade")
