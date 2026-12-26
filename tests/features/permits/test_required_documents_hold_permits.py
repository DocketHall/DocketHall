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


"""Required documents hold approval and issue until they arrive, or staff say why they need not."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import attach

URL = "/api/permits"
MISSING = "Design Plans, Land Survey / Photos"


@pytest.fixture
def permit(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permit_uses SET requires_plans = TRUE, requires_survey = TRUE WHERE id = %s", permit["permit_use_id"])
    return permit


def patch(admin, permit, **body):
    return admin.patch(f"{URL}/{permit['id']}", json=body)


@pytest.mark.parametrize("status", ["approved", "issued"])
@pytest.mark.parametrize("flags", [{}, {"override_compliance": True, "override_reason": "Please"}])
def test_a_missing_document_holds_it(admin_client, permit, status, flags):
    res = patch(admin_client, permit, status=status, **flags)
    assert res.status_code == 400 and f"Required documents are missing: {MISSING}." in res.json()["detail"], res.text
    assert ok(admin_client.get(f"{URL}/{permit['id']}"))["status"] == "submitted"


@pytest.mark.parametrize("status", ["approved", "issued"])
def test_an_override_needs_a_reason(admin_client, permit, status):
    res = patch(admin_client, permit, status=status, override_gates=True, override_reason="  ")
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "override_reason"], res.text


@pytest.mark.parametrize(("status", "action"), [("approved", "Approved With Override"), ("issued", "Issued With Override")])
def test_an_override_is_recorded(admin_client, permit, status, action):
    saved = ok(patch(admin_client, permit, status=status, override_gates=True, override_reason="Plans are on paper"))
    assert saved["status"] == status
    [entry] = [a for a in saved["activity_log"] if a["action"] == action]
    unpaid = "; a balance of $100.00 was unpaid" if status == "issued" else ""
    assert entry["note"] == f"Plans are on paper (Overrode: required documents were missing: {MISSING}{unpaid})"
    logged = sql("SELECT summary FROM core_audit_log WHERE action = 'permits.gates_override'")[0]
    assert logged.startswith(f"{status.title()} {permit['permit_number']} although required documents were missing")


def test_issue_asks_again_after_an_approval_was_overridden(admin_client, permit):
    ok(patch(admin_client, permit, status="approved", override_gates=True, override_reason="Coming by mail"))
    assert patch(admin_client, permit, status="issued").status_code == 400


@pytest.mark.parametrize("status", ["approved", "issued"])
def test_nothing_holds_it_once_the_documents_arrive(admin_client, permit, status):
    ok(attach(admin_client, permit, "Design Plans"), 201)
    ok(attach(admin_client, permit, "Land Survey / Photos", "survey.pdf"), 201)
    assert ok(patch(admin_client, permit, status=status))["status"] == status


def test_it_can_still_be_denied(admin_client, permit):
    assert ok(patch(admin_client, permit, status="denied", review_notes="Not allowed here."))["status"] == "denied"


def test_an_unpaid_escrow_holds_issue_but_not_approval(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET escrow_required_cents = 5000 WHERE id = %s", permit["id"])
    assert ok(patch(admin_client, permit, status="approved"))["status"] == "approved"
    assert patch(admin_client, permit, status="issued").status_code == 400


def test_a_permit_issued_unpaid_never_tells_the_applicant_it_is_paid(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    assert patch(admin_client, permit, status="approved", payment_status="paid").status_code == 400
    ok(patch(admin_client, permit, status="approved"))
    assert patch(admin_client, permit, status="issued", payment_status="paid").status_code == 400
    ok(patch(admin_client, permit, status="issued"))
    seen = ok(applicant_client.get(f"{URL}/{permit['id']}"))
    assert (seen["status"], seen["payment_status"], seen["fee_summary"]["balance_due_cents"]) == ("issued", "unpaid", 10000)
