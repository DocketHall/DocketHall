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


"""Messages between a resident and city staff about a complaint."""

import pytest

from tests.support.complaints import during, file_complaint, say
from tests.support.payments import ok, sql


@pytest.fixture()
def complaint(applicant_client):
    return file_complaint(applicant_client)


def add_messages(complaint, count):
    sql("INSERT INTO complaint_messages (complaint_id, sender_username, sender_role, body) "
        "SELECT %s, 'pat', 'applicant', 'Hello' FROM generate_series(1, %s)", complaint["id"], count)


def messages(complaint):
    return sql("SELECT count(*) FROM complaint_messages WHERE complaint_id = %s", complaint["id"])[0]


@pytest.mark.parametrize("status", ["resolved", "dismissed"])
def test_only_staff_write_on_a_closed_complaint(admin_client, applicant_client, complaint, status):
    ok(admin_client.patch(f"/api/complaints/{complaint['id']}", json={"status": status, "final_resolution": "Closed"}))
    assert say(applicant_client, complaint).status_code == 409
    assert messages(complaint) == 0
    ok(say(admin_client, complaint, "Closed as agreed"), 201)


def test_a_complaint_takes_fifty_messages_from_residents(admin_client, applicant_client, complaint):
    add_messages(complaint, 49)
    ok(say(applicant_client, complaint), 201)
    assert say(applicant_client, complaint).status_code == 429
    assert messages(complaint) == 50
    ok(say(admin_client, complaint), 201)


def test_the_last_place_goes_to_one_of_two_simultaneous_messages(applicant_client, complaint):
    add_messages(complaint, 49)
    hold = "SELECT 1 FROM complaints WHERE id = %s FOR UPDATE"
    answers = during(hold, (complaint["id"],), *[lambda: say(applicant_client, complaint)] * 2)
    assert sorted(a.status_code for a in answers) == [201, 429]


def test_a_message_sent_while_staff_close_the_complaint_is_refused(applicant_client, complaint):
    close = "UPDATE complaints SET status = 'resolved' WHERE id = %s"
    assert during(close, (complaint["id"],), lambda: say(applicant_client, complaint))[0].status_code == 409
    assert messages(complaint) == 0


@pytest.mark.parametrize("given", ["reach.me@example.com", ""])
def test_a_reply_goes_to_the_address_on_the_complaint_or_else_the_accounts(admin_client, applicant_client, monkeypatch, given):
    complaint = file_complaint(applicant_client, complainant_email=given)
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, *_, **__: sent.append(to))
    ok(say(admin_client, complaint, "We will look"), 201)
    assert sent == [[given or ok(applicant_client.get("/api/me"))["email"]]]


@pytest.mark.parametrize("sender", ["resident", "staff"])
def test_a_message_and_its_mail_are_saved_together(admin_client, applicant_client, complaint, monkeypatch, sender):
    def cannot_save(*_, **__):
        raise RuntimeError("cannot save the message")

    for name in ("app.modules.complaints.messages.send_notification_email", "app.messages.mail.send_direct_email"):
        monkeypatch.setattr(name, cannot_save)
    with pytest.raises(RuntimeError):
        say(applicant_client if sender == "resident" else admin_client, complaint)
    assert messages(complaint) == 0


def test_an_empty_message_is_refused(applicant_client, complaint):
    assert say(applicant_client, complaint, "   ").status_code == 422
    assert messages(complaint) == 0


def test_the_resident_is_not_mailed_an_internal_note(admin_client, complaint, monkeypatch):
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, *_, **__: sent.append(to))
    ok(say(admin_client, complaint, "Between us", is_internal=True), 201)
    assert sent == []


@pytest.mark.parametrize(("address", "allowed", "mailed"), [
    ("pat@example.com", True, True), ("pat@example.com", False, False), ("front desk", True, False),
])
def test_a_receipt_goes_only_to_an_email_address_within_its_limit(monkeypatch, address, allowed, mailed):
    from app.messages import receipts as module

    sent = []
    monkeypatch.setattr(module, "check_public_confirm_email_rate_limit", lambda _email, _purpose: allowed)
    monkeypatch.setattr(module.mail, "send_direct_email", lambda to, *_, **__: sent.append(to))
    held = module.send_receipt(None, address, "Received", "Your number is 1", "/#complaints", purpose="complaint")
    assert sent == ([[address]] if mailed else [])
    assert held is (address == "pat@example.com" and not allowed)


@pytest.mark.parametrize(("address", "mail_works", "emailed"), [
    ("pat@example.com", True, True), ("", True, False), ("pat@example.com", False, False)])
def test_staff_learn_whether_anybody_was_emailed(admin_client, anon_client, address, mail_works, emailed):
    from tests.support.outbox import mail_settings

    if mail_works:
        mail_settings()
    complaint = file_complaint(anon_client, complainant_email=address)
    assert ok(say(admin_client, complaint, "We will look"), 201)["complainant_emailed"] is emailed
    assert messages(complaint) == 1
    assert "complainant_emailed" not in ok(say(admin_client, complaint, "Call the owner", is_internal=True), 201)


def test_the_resident_reads_replies_but_not_internal_notes(admin_client, applicant_client, complaint):
    ok(say(admin_client, complaint, "We will visit"), 201)
    ok(say(admin_client, complaint, "Between us", is_internal=True), 201)

    (theirs,) = ok(applicant_client.get("/api/complaints/mine"))["items"]
    assert [m["body"] for m in theirs["messages"]] == ["We will visit"]
    for_staff = ok(admin_client.get(f"/api/complaints/{complaint['id']}"))
    assert [m["body"] for m in for_staff["messages"]] == ["We will visit", "Between us"]
