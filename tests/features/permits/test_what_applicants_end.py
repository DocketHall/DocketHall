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

"""An applicant withdraws their own application, and cancels their own inspection, while they still may."""

from collections import Counter

import pytest

from tests.features.licensing.test_renewal_fee_on_a_bill import pay, renewal  # noqa: F401
from tests.support.days import day
from tests.support.outbox import mail_settings, waiting_mail
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import set_status, sign_up
from tests.support.questions import agree, question as asked


@pytest.fixture()
def permit(admin_client, applicant_client):
    mail_settings()
    sql("UPDATE users SET email_verified = TRUE")
    made = make_permit(admin_client, applicant_client)
    sql("DELETE FROM core_outbox")
    return made


def withdraw(client, permit, send=agree):
    return send(client, "POST", f"/api/permits/{permit['id']}/withdraw")


def once(client, method, url):
    """Send it without answering a question."""
    return client.request(method, url)


def status(permit):
    return sql("SELECT status FROM permits WHERE id = %s", permit["id"])[0]


def visit(admin, permit, when, result="scheduled"):
    made = ok(admin.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": "Framing", "scheduled_date": when}), 201)["inspections"][-1]
    sql("UPDATE permit_inspections SET result = %s WHERE id = %s", result, made["id"])
    sql("DELETE FROM core_outbox")
    return made["id"]


def cancel(client, permit, visit_id, send=agree):
    return send(client, "POST", f"/api/permits/{permit['id']}/inspections/{visit_id}/cancel")


def offered(client, permit):
    """What the screens may offer: withdrawing, and cancelling each visit."""
    seen = ok(client.get(f"/api/permits/{permit['id']}"))
    return seen["can_withdraw"], [i["can_cancel"] for i in seen["inspections"]]


@pytest.mark.parametrize("before", ["submitted", "under_review", "needs_info", "approved"])
def test_the_applicant_withdraws_until_the_permit_is_issued(applicant_client, permit, before):
    set_status(permit, before)
    assert offered(applicant_client, permit)[0]
    done = ok(withdraw(applicant_client, permit))
    assert (done["status"], done["can_withdraw"], done["told"].endswith("was emailed.")) == ("withdrawn", False, True)
    username = sql("SELECT applicant_username FROM permits WHERE id = %s", permit["id"])[0]
    assert sql("SELECT actor_username, note FROM permit_activity_log WHERE permit_id = %s AND action = 'Applicant Withdrew'", permit["id"]) == (
        username, f"{before.replace('_', ' ')} -> withdrawn")
    [who, what] = sql("SELECT actor_username, summary FROM core_audit_log WHERE action = 'permit.status_changed'")
    assert who == username and what.endswith("-> withdrawn (by the applicant)")


@pytest.mark.parametrize("before", ["draft", "issued", "denied", "closed", "withdrawn", "revoked", "expired", "cancelled"])
def test_what_is_issued_finished_or_never_sent_in_cannot_be_withdrawn(applicant_client, permit, before):
    set_status(permit, before)
    refused = withdraw(applicant_client, permit)
    assert (refused.status_code, status(permit), offered(applicant_client, permit)[0]) == (409, before, False)
    assert ("Delete the draft" if before == "draft" else f"This permit is {before}") in refused.json()["detail"]


def test_a_sold_permit_is_not_withdrawn(applicant_client, permit, monkeypatch):
    monkeypatch.setattr("app.modules.permits.loading.permits_sold_by_modules", lambda conn: {permit["id"]})
    refused = withdraw(applicant_client, permit)
    assert (refused.status_code, "came with a purchase" in refused.text, status(permit)) == (409, True, "submitted")
    assert not offered(applicant_client, permit)[0]


def test_only_the_applicant_withdraws_and_staff_keep_their_own_way(admin_client, api_app, permit):
    assert withdraw(sign_up(api_app), permit).status_code == 403
    refused = withdraw(admin_client, permit)
    assert (refused.status_code, "Permit Review Queue" in refused.text, status(permit)) == (409, True, "submitted")
    assert not offered(admin_client, permit)[0]
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "withdrawn"}))


def test_the_question_says_what_stops_and_what_becomes_of_the_fee(admin_client, applicant_client, permit):
    visit(admin_client, permit, day(5))
    question = asked(withdraw(applicant_client, permit, once))
    assert status(permit) == "submitted"
    assert question["title"] == f"Withdraw application {permit['permit_number']}?"
    assert question["because"] == [
        "The city stops its review, and no permit is issued.", "1 inspection still to come will be cancelled.",
        "The unpaid $100.00 is no longer asked for.", "You cannot undo this. To go ahead later, you would send in a new application."]
    ok(admin_client.post(f"/api/permits/{permit['id']}/fees", json={"entry_type": "payment", "description": "Cash", "amount_dollars": 100}), 201)
    because = asked(withdraw(applicant_client, permit, once))["because"]
    assert "This does not refund what is already paid. The city decides about refunds: contact City Hall." in because
    assert "no longer asked for" not in " ".join(because)


def test_withdrawing_cancels_the_visits_and_asks_for_no_more_money(admin_client, applicant_client, permit):
    visit(admin_client, permit, day(5))
    done = ok(withdraw(applicant_client, permit))
    assert [i["result"] for i in done["inspections"]] == ["cancelled"]
    assert done["fee_summary"]["balance_due_cents"] == 0


def test_the_bill_of_a_renewal_stays_open_and_the_question_says_so(admin_client, applicant_client, renewal):  # noqa: F811
    pid, reference, bill_id = renewal
    because = " ".join(asked(withdraw(applicant_client, {"id": pid}, once))["because"])
    assert f"Bill {reference} stays open." in because and "refund" not in because
    pay(admin_client, bill_id, "30")
    assert "does not refund" in " ".join(asked(withdraw(applicant_client, {"id": pid}, once))["because"])


def mailed_once(applicant, staff, words):
    """The applicant and the member of staff who watches the permit each hear of it once."""
    mail = Counter(address for address, _, _ in waiting_mail())
    assert (mail[applicant], mail[staff], sum(mail.values())) == (1, 1, 2), waiting_mail()
    assert all(words in f"{subject} {body}".lower() for _, subject, body in waiting_mail())


@pytest.fixture()
def people(api_app, admin_client, applicant_client, permit):
    """The addresses of the applicant, and of one who watches the permit."""
    watcher = sign_up(api_app, "admin_staff", "permits.manage").user
    ok(admin_client.put(f"/api/permits/{permit['id']}/watchers", json={"user_ids": [watcher["id"]]}))
    sql("DELETE FROM core_outbox")
    applicant = sql("SELECT u.email FROM users u JOIN permits p ON p.applicant_user_id = u.id WHERE p.id = %s", permit["id"])[0]
    return applicant, watcher["email"]


def test_each_is_emailed_once_of_a_withdrawal(applicant_client, permit, people):
    ok(withdraw(applicant_client, permit))
    mailed_once(*people, "withdr")


def test_each_is_emailed_once_of_a_cancelled_visit(admin_client, applicant_client, permit, people):
    ok(cancel(applicant_client, permit, visit(admin_client, permit, day(5))))
    mailed_once(*people, "cancelled")


@pytest.mark.parametrize("days_away", [None, 1, 30])
@pytest.mark.parametrize("awaiting", [True, False])
def test_the_applicant_cancels_a_visit_before_its_day(admin_client, applicant_client, permit, days_away, awaiting):
    visit_id = visit(admin_client, permit, day(days_away) if days_away else "")
    sql("UPDATE permit_inspections SET awaiting_confirmation = %s WHERE id = %s", awaiting, visit_id)
    assert offered(applicant_client, permit)[1] == [True]
    question = asked(cancel(applicant_client, permit, visit_id, once))
    assert question["because"][-1] == "You cannot undo this, but you can ask for a new inspection."
    done = ok(cancel(applicant_client, permit, visit_id))
    assert [(i["result"], i["can_cancel"]) for i in done["inspections"]] == [("cancelled", False)]
    who, note = sql("SELECT actor_username, note FROM permit_activity_log WHERE permit_id = %s AND action = 'Inspection Updated'", permit["id"])
    assert (who, note) == (sql("SELECT applicant_username FROM permits WHERE id = %s", permit["id"])[0], "Framing -> cancelled (by the applicant)")


@pytest.mark.parametrize(("offset", "result", "why"), [
    (0, "scheduled", "has come"), (-1, "scheduled", "has come"), (5, "passed", "is passed"), (5, "cancelled", "is cancelled")])
def test_a_visit_is_not_cancelled_from_its_day_on_nor_when_it_is_over(admin_client, applicant_client, permit, offset, result, why):
    visit_id = visit(admin_client, permit, day(5), result)
    sql("UPDATE permit_inspections SET scheduled_date = %s WHERE id = %s", day(offset), visit_id)
    refused = cancel(applicant_client, permit, visit_id)
    assert (refused.status_code, why in refused.json()["detail"], offered(applicant_client, permit)[1]) == (409, True, [False]), refused.text
    assert sql("SELECT result FROM permit_inspections WHERE id = %s", visit_id) == (result,)


def test_nobody_cancels_a_visit_to_another_persons_permit(admin_client, applicant_client, api_app, permit):
    visit_id = visit(admin_client, permit, day(5))
    stranger = sign_up(api_app)
    assert cancel(stranger, permit, visit_id).status_code == 403
    own = make_permit(admin_client, stranger)
    assert cancel(stranger, own, visit_id).status_code == 404
    assert sql("SELECT result FROM permit_inspections WHERE id = %s", visit_id) == ("scheduled",)


def test_staff_still_cancel_on_the_day_itself(admin_client, permit):
    visit_id = visit(admin_client, permit, day(0))
    assert offered(admin_client, permit)[1] == [False]
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{visit_id}", json={"result": "cancelled"}))
