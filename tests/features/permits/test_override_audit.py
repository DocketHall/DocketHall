"""The audit log says who overrode what was holding a permit back, and what else they changed."""
import pytest
from fastapi import HTTPException

from tests.support.complaints import audits
from tests.support.payments import clerk, make_permit, ok, sql
from tests.support.questions import agree


def patch(client, permit, status, **body):
    return ok(client.patch(f"/api/permits/{permit['id']}", json={"status": status, **body}))


def summaries(action):
    row = sql("SELECT array_agg(summary ORDER BY id) FROM core_audit_log WHERE action = %s", action)
    return row[0] or []


def held_permit(admin, applicant, escrow_cents=0, prerequisite=False):
    """A permit held back by an escrow deposit, an unissued prerequisite, both or neither."""
    over = {"property_address": "10 Gate St"}
    first = None
    if prerequisite:
        first = make_permit(admin, applicant, fee="", **over)
        over["prerequisite_permit_id"] = first["id"]
    permit = make_permit(admin, applicant, fee="", **over)
    sql("UPDATE permits SET escrow_required_cents = %s WHERE id = %s", escrow_cents, permit["id"])
    return permit, first


def past(client, permit, status, reason):
    return ok(agree(client, "PATCH", f"/api/permits/{permit['id']}", json={"status": status}, reason=reason))


def test_one_question_lists_everything_and_both_logs_keep_the_reason(admin_client, applicant_client):
    permit, first = held_permit(admin_client, applicant_client, escrow_cents=50000, prerequisite=True)
    number = permit["permit_number"]
    held = [f"A permit that must come first is not approved: {first['permit_number']}.",
            "An escrow deposit of $500.00 has not been received."]
    question = admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued"}).json()["question"]
    assert (question["title"], question["because"]) == (f"Issue permit {number} anyway?", held)
    out = past(clerk("permits.manage"), permit, "issued", " Deposit is in the mail ")
    (who, *what), = audits("permits.override")
    assert who.startswith("clerk_") and what == ["permits.override", "permits", str(permit["id"])]
    assert summaries("permits.override") == [f"Issued {number} although: {' '.join(held)} Reason: Deposit is in the mail"]
    noted = [f"Deposit is in the mail (Overrode: {' '.join(held)})"]
    assert [e["note"] for e in out["activity_log"] if e["action"] == "Issued With Override"] == noted
    url = f"/api/permits/{permit['id']}"
    for seen in (applicant_client.get(url), applicant_client.get("/api/permits/mine")):
        assert seen.status_code == 200 and "in the mail" not in seen.text


def test_an_unpaid_fee_is_listed_only_when_something_else_holds_the_permit(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$1,250.00")
    sql("UPDATE permits SET escrow_required_cents = 50000 WHERE id = %s", permit["id"])
    past(admin_client, permit, "issued", "Council said so")
    assert "A balance of $1,250.00 is unpaid." in summaries("permits.override")[0]
    unpaid = make_permit(admin_client, applicant_client)
    patch(admin_client, unpaid, "issued")
    assert "Override" not in activity(unpaid)


@pytest.mark.parametrize("held_by", [{"escrow_cents": 50000}, {"prerequisite": True}])
def test_nothing_sent_with_a_held_status_is_saved(admin_client, applicant_client, held_by):
    permit, _ = held_permit(admin_client, applicant_client, **held_by)
    res = admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued", "owner_name": "Sam Owner"})
    assert res.status_code == 409
    assert sql("SELECT status, owner_name FROM permits WHERE id = %s", permit["id"]) == ("submitted", permit["owner_name"])
    assert audits("permits.override") == []
    patch(admin_client, permit, "approved")  # neither holds an approval


def test_the_assistant_cannot_override_a_check(admin_client, applicant_client):
    from app.modules.permits.handlers import update_permit_status_tool

    permit, _ = held_permit(admin_client, applicant_client, escrow_cents=50000)
    with pytest.raises(HTTPException) as refused:
        update_permit_status_tool(
            {"permit_number": permit["permit_number"], "status": "issued"},
            {"id": 1, "username": "admin", "role": "admin", "permissions": ["permits.manage"]},
        )
    assert "An escrow deposit of $500.00" in refused.value.detail
    assert sql("SELECT status FROM permits WHERE id = %s", permit["id"])[0] == "submitted"


def closable_permit(admin, applicant, fee):
    permit = make_permit(admin, applicant, fee=fee)
    patch(admin, permit, "issued")
    return permit


def activity(permit):
    return sql("SELECT string_agg(action, ', ') FROM permit_activity_log WHERE permit_id = %s", permit["id"])[0]


def test_the_audit_log_names_who_closed_a_permit_with_money_owing(admin_client, applicant_client):
    permit = closable_permit(admin_client, applicant_client, "$100.00")
    past(clerk("permits.manage"), permit, "closed", "Paid in cash years ago")
    assert audits("permits.override")[0][0].startswith("clerk_")
    assert summaries("permits.override") == [
        f"Closed {permit['permit_number']} although: A balance of $100.00 is unpaid. Reason: Paid in cash years ago"
    ]
    assert "Closed With Override" in activity(permit)


def test_a_permit_with_nothing_owing_closes_without_a_question(admin_client, applicant_client):
    free = closable_permit(admin_client, applicant_client, "")
    patch(admin_client, free, "closed")
    paid = closable_permit(admin_client, applicant_client, "$100.00")
    payment = {"entry_type": "payment", "description": "Check", "amount_dollars": 100}
    ok(agree(admin_client, "POST", f"/api/permits/{paid['id']}/fees", json=payment), 201)
    patch(admin_client, paid, "closed")
    assert audits("permits.override") == []


def test_other_edits_sent_with_a_status_change_are_audited(admin_client, applicant_client):
    permit, _ = held_permit(admin_client, applicant_client)
    patch(admin_client, permit, "under_review", assigned_to="admin", owner_name="Sam Owner")
    patch(admin_client, permit, "approved", review_notes="Looks right")
    patch(admin_client, permit, "issued")  # nothing but the status
    number = permit["permit_number"]
    assert summaries("permit.updated") == [
        f"{number}: Assigned -> admin, Application Details Updated (owner name)",
        f"{number}: Review notes updated",
    ]
    assert len(summaries("permit.status_changed")) == 3
