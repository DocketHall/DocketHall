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
    ok(admin_client.patch(f"/api/complaints/{complaint['id']}", json={"status": status}))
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


@pytest.mark.parametrize("sender", ["resident", "staff"])
def test_mail_goes_out_after_the_message_is_saved(admin_client, applicant_client, complaint, monkeypatch, sender):
    saved = []
    # `messages` uses its own connection, so it sees only what has been saved.
    monkeypatch.setattr("app.complaints.enforcement.send_notification_email", lambda *a, **kw: saved.append(messages(complaint)))
    monkeypatch.setattr("app.integrations.send_direct_email", lambda *a, **kw: saved.append(messages(complaint)))
    ok(say(applicant_client if sender == "resident" else admin_client, complaint), 201)
    assert saved == [1]
