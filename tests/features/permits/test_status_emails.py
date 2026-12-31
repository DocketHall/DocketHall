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
"""What an applicant is told about a permit, its inspections and its As-Built drawing: in plain words, with what to do next."""

import pytest

from app.values.dates import in_words
from app.modules.permits.inspections.visits import _result_text
from app.modules.permits.schema import INSPECTION_RESULTS, STORED_PERMIT_STATUSES
from app.modules.permits.status.emails import status_news
from tests.support.days import day
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import attach, catch_mail, permit_with_status
from tests.support.questions import agree


@pytest.mark.parametrize("status", STORED_PERMIT_STATUSES)
def test_every_status_of_a_permit_is_a_sentence_with_a_next_step(status):
    headline, happened, next_step = status_news(status, "submitted", "P-1 (1 Elm St)")
    assert happened.startswith("Your permit application P-1 (1 Elm St) ") and happened.endswith(".")
    assert "_" not in headline + happened + next_step and "'" not in happened
    assert bool(next_step) == (status != "issued")  # the lines about an issued permit say what comes next


@pytest.mark.parametrize("status", ["approved", "issued"])
def test_a_reinstated_permit_is_not_called_newly_approved(status):
    headline, happened, _ = status_news(status, "revoked", "P-1 (1 Elm St)")
    assert headline == "Reinstated"
    assert happened == f"The city has withdrawn the revocation of your permit P-1 (1 Elm St). It is {status} again."


@pytest.mark.parametrize("result", INSPECTION_RESULTS)
def test_every_inspection_result_says_what_to_do(result):
    text = _result_text("Framing", result, "", [], "")
    happened, *more = text.split("\n\n")
    assert happened.startswith("Framing ") and more
    assert ("What to do next: make the corrections" in text) == (result in ("failed", "partial"))


def test_approval_without_a_fee_says_the_permit_is_still_to_come(admin_client, applicant_client, monkeypatch):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET applicant_email = 'alex@example.com', applicant_email_set_by = 'admin' WHERE id = %s", permit["id"])
    mail = catch_mail(monkeypatch)
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "approved"}))
    (body,) = [body for to, subject, body in mail if to == ["alex@example.com"] and subject.endswith(": Approved")]
    assert "was approved." in body and body.endswith("The permit is not issued yet. We will email you when it is.")
    ((_, _, staff),) = [m for m in mail if m[0] == "permits_updated"]
    assert "Status: approved (was submitted)" in staff


@pytest.mark.parametrize(("visit", "said"), [
    ({"result": "passed", "scheduled_date": "2026-01-05"}, " passed on 5 Jan 2026."),
    ({"result": "scheduled"}, " is scheduled for {day}."),
    ({"result": "passed"}, " passed."),
])
def test_an_inspection_staff_add_is_told_in_a_sentence(admin_client, applicant_client, monkeypatch, visit, said):
    if "{day}" in said:
        visit, said = {**visit, "scheduled_date": day()}, said.format(day=in_words(day()))
    permit = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permits SET applicant_email = 'alex@example.com', applicant_email_set_by = 'admin' WHERE id = %s", permit["id"])
    mail = catch_mail(monkeypatch)
    ok(admin_client.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": "Framing", **visit}), 201)
    (body,) = [body for to, _, body in mail if to == ["alex@example.com"]]
    assert f"({permit['property_address']}){said}" in body


@pytest.mark.parametrize(("action", "notes", "said"), [
    ("approve", "", "The city approved your As-Built drawing"),
    ("request_revisions", "Show the setback", "add the new drawing on the permit's Documents tab.\n\nNotes from the city:\nShow the setback"),
])
def test_an_as_built_decision_says_what_to_do(admin_client, applicant_client, monkeypatch, action, notes, said):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permit_types SET requires_as_built = TRUE WHERE id = %s", permit["permit_type_id"])
    sql("UPDATE permits SET as_built_status = 'under_review', applicant_email = 'alex@example.com', applicant_email_set_by = 'admin' WHERE id = %s", permit["id"])
    ok(attach(admin_client, permit, "As-Built"), 201)
    mail = catch_mail(monkeypatch)
    ok(agree(admin_client, "POST", f"/api/permits/{permit['id']}/as-built/review", json={"action": action, "notes": notes}))
    (body,) = [body for to, _, body in mail if to == ["alex@example.com"]]
    assert said in body and "status is now" not in body and ("Notes from the city" in body) == bool(notes)


def test_a_step_that_does_not_apply_is_named_in_words(admin_client, applicant_client, monkeypatch):
    permit = make_permit(admin_client, applicant_client)
    mail = catch_mail(monkeypatch)
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Plan check", "status": "na"}), 201)
    assert any("Step: Plan check (not applicable)" in body for _, _, body in mail)


@pytest.mark.parametrize(("ways", "said"), [
    ({"stripe_enabled": True, "pay_url": ""}, "Pay by card on the permit's page."),
    ({"stripe_enabled": True, "pay_url": "https://pay.example.com"}, "Pay by card on the permit's page."),
    ({"stripe_enabled": False, "pay_url": "https://pay.example.com"}, "Pay online: https://pay.example.com"),
    ({"stripe_enabled": False, "pay_url": ""}, "Contact City Hall to pay."),
])
def test_a_fee_always_says_how_to_pay_it(ways, said):
    from app.modules.permits.notices import payment_request_text, received_text

    permit = {"fee_summary": {"balance_due_cents": 500}, "missing_documents": ["Plans"]}
    text = received_text(permit, {"payable": True, **ways})
    assert f"Fee Amount: $5.00\n{said}" in text and "Add them on the permit's Documents tab." in text
    assert "Fee Amount" not in received_text(permit, {"payable": False})
    asked = payment_request_text(permit, {"payable": True, "instructions": "", **ways})
    assert ("Contact City Hall to pay." in asked) == (said == "Contact City Hall to pay.")
