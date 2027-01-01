# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Answers to a form are emailed to the addresses on it: one by one, and together when many arrive at once."""

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.website import limit_visitors
from tests.support.questions import agree

COMBINED = "Many responses arrived at once"


@pytest.fixture()
def mail(monkeypatch):
    """The messages sent to people: [(addresses, subject, body)]."""
    sent = []

    def send(to, subject, body, **_):
        sent.append((to, subject, body))
        return len(to)

    monkeypatch.setattr("app.messages.mail.send_direct_email", send)
    limit_visitors(monkeypatch)
    return sent


def make_form(admin, **over):
    return ok(agree(admin, "POST", "/api/forms", json={
        "title": "Survey", "fields": [{"key": "note", "label": "Note"}], "forward_emails": "clerk@example.com", **over}), 201)["id"]


def answers_waiting(form, count, age="0 minutes", note="Hi"):
    sql("INSERT INTO city_form_submissions (form_id, responses, forward_status, created_at) "
        "SELECT %s, jsonb_build_object('note', %s::text || ' ' || n), 'waiting', now() - %s::interval FROM generate_series(1, %s) n",
        form, note, age, count)


def statuses(admin, form):
    """How each answer stands, oldest first."""
    return [s["forward_status"] for s in reversed(ok(admin.get(f"/api/forms/{form}/submissions")))]


def run_job():
    from app.modules.communications import forms
    from app.tenancy import tenant_context

    with tenant_context("default", "public"):
        forms.send_waiting_answers()


def test_answers_over_the_limit_wait_and_are_sent_together(admin_client, anon_client, mail, monkeypatch):
    from app.modules.communications.forms import forwarding

    allowed = iter([True, False, False])
    monkeypatch.setattr(forwarding, "check_form_forward_email_rate_limit", lambda _: next(allowed))
    form = make_form(admin_client)
    for note in ("First", "Second", "Third"):
        ok(anon_client.post(f"/api/forms/public/{form}/submit", json={"submitter_name": "Pat", "responses": {"note": note}}), 201)
    assert statuses(admin_client, form) == ["sent", "waiting", "waiting"]
    run_job()
    assert statuses(admin_client, form) == ["sent"] * 3
    alone, together = mail
    assert "First" in alone[2] and COMBINED not in alone[2]
    assert together[0] == ["clerk@example.com"]
    assert COMBINED in together[2] and "- Note: Second" in together[2] and "- Note: Third" in together[2]
    assert "First" not in together[2]


def test_an_answer_forwarded_at_once_is_the_one_just_given(admin_client, anon_client, mail):
    form = make_form(admin_client)
    for note in ("First", "Second"):
        ok(anon_client.post(f"/api/forms/public/{form}/submit", json={"submitter_name": "Pat", "responses": {"note": note}}), 201)
    first, second = (body for _, _, body in mail)
    assert "- Note: First" in first and "- Note: Second" in second and "First" not in second


def test_a_flood_makes_one_message_in_ten_minutes(admin_client, mail):
    form, other = make_form(admin_client), make_form(admin_client)
    answers_waiting(form, 150)
    answers_waiting(other, 1)
    for _ in range(3):
        run_job()
    assert len(mail) == 2  # one for each form
    assert statuses(admin_client, form) == ["sent"] * 100 + ["waiting"] * 50


def test_very_long_answers_are_split_over_several_messages(admin_client, mail):
    form = make_form(admin_client)
    answers_waiting(form, 5, note="x" * 60_000)
    run_job()
    assert len(mail[0][2]) < 210_000
    assert statuses(admin_client, form) == ["sent"] * 3 + ["waiting"] * 2


def test_old_answers_and_those_with_nowhere_to_go_are_marked_as_not_sent(admin_client, mail):
    old, removed = make_form(admin_client), make_form(admin_client, forward_emails="")
    answers_waiting(old, 1, age="4 days")
    answers_waiting(removed, 1)
    run_job()
    assert mail == []
    assert statuses(admin_client, old) == statuses(admin_client, removed) == ["not_sent"]


def test_staff_see_that_an_answer_was_not_forwarded_while_email_is_off(admin_client, anon_client):
    form, silent = make_form(admin_client), make_form(admin_client, forward_emails="")
    for number in (form, silent):
        ok(anon_client.post(f"/api/forms/public/{number}/submit", json={"responses": {"note": "Hi"}}), 201)
    assert (statuses(admin_client, form), statuses(admin_client, silent)) == (["not_sent"], [""])
    mail_settings()
    ok(anon_client.post(f"/api/forms/public/{form}/submit", json={"responses": {"note": "Hi"}}), 201)
    assert statuses(admin_client, form) == ["not_sent", "sent"]
    assert sql("SELECT count(*) FROM core_outbox WHERE recipient = 'clerk@example.com'") == (1,)
