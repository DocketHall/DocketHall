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

"""The mail a request leads to, collected as a mail server would receive it."""
"""What someone who reported a problem is told about each status: in plain words, with what to do next."""

import pytest

from app.modules.complaints.schema import VALID_STATUSES
from app.modules.complaints.status_emails import complaint_news, work_order_news
from tests.support.complaints import file_complaint, say, staff
from tests.support.mail import collect, to
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql


@pytest.mark.parametrize("status", sorted(VALID_STATUSES))
def test_every_status_of_a_complaint_is_a_sentence_with_a_next_step(status):
    headline, text = complaint_news(status, "CMP-1", " Fence removed. ")
    happened, resolution, next_step = text.split("\n\n")
    assert "your complaint CMP-1" in happened and happened.endswith(".") and resolution == "Fence removed."
    assert "_" not in headline + text and "'" not in text.replace("city's", "")
    assert next_step.startswith(("You do not need to do anything now.", "If the problem", "Contact City Hall"))
    assert complaint_news(status, "CMP-1", "") == (headline, f"{happened}\n\n{next_step}")


@pytest.mark.parametrize(("status", "said", "next_step"), [
    ("in_progress", "has started work on", "You do not need to do anything."),
    ("completed", "has finished the work for", "If the problem is still there"),
    ("cancelled", "has cancelled", "If the problem is still there"),
])
def test_a_311_request_says_what_happened_and_what_to_do(status, said, next_step):
    _, text = work_order_news(status, "WO-1", "Filled")
    happened, notes, after = text.split("\n\n")
    assert happened == f"The city {said} 311 service request WO-1." and notes == "Filled" and after.startswith(next_step)


@pytest.mark.parametrize(("signed_in", "status", "how"), [
    (True, "investigating", "open your complaint and send a message"),
    (True, "resolved", "contact City Hall and give this number"),
    (False, "investigating", "contact City Hall and give this number"),
])
def test_an_update_says_how_to_reply(admin_client, anon_client, api_app, monkeypatch, signed_in, status, how):
    resident = staff(api_app, "complaints.submit", role="applicant")
    address = "robin@example.com"
    case = file_complaint(resident if signed_in else anon_client, "" if signed_in else "/public", complainant_name="Robin", complainant_email=address)
    sql("UPDATE complaints SET status = %s, complainant_email = %s WHERE id = %s", status, address, case["id"])
    sent = collect(monkeypatch)
    ok(say(admin_client, case, "We visited."), 201)
    (mail,) = to(sent, address)
    assert f"We visited.\n\nTo reply, {how}." in mail["body"]


def test_a_change_of_status_says_whether_the_complainant_was_emailed_and_never_their_address(admin_client):
    mail_settings()
    case = file_complaint(admin_client, "", complainant_name="Robin", complainant_email="robin@example.com")
    url, emailed = f"/api/complaints/{case['id']}", "The person who complained was emailed."
    assert ok(admin_client.patch(url, json={"assigned_to": "Sam"}))["told"] == ""
    assert ok(admin_client.patch(url, json={"status": "investigating"}))["told"] == emailed
    done = {"outcome": "in_compliance", "resolve_if_compliant": True}
    assert ok(admin_client.post(f"{url}/reinspections", json={"outcome": "non_compliant"}), 201)["told"] == ""
    assert ok(admin_client.post(f"{url}/reinspections", json=done), 201)["told"] == emailed
    nobody = file_complaint(admin_client, "", complainant_email="")
    assert ok(admin_client.patch(f"/api/complaints/{nobody['id']}", json={"status": "investigating"}))["told"] == (
        "The person who complained gave no email address, so nobody was emailed.")
