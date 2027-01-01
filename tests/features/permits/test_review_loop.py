"""Asking an applicant for changes, getting them back, and moving on to payment and issuance."""

import uuid

import pytest

from tests.support.questions import agree
from tests.support.payments import sql
from tests.support.pdf_files import small_pdf


@pytest.fixture()
def sent(monkeypatch, applicant_client):
    """Emails sent. The applicant's address is verified, because the city only writes to verified ones."""
    from app.db import pool

    with pool.connection() as conn:
        username = applicant_client.get("/api/me").json()["username"]
        conn.execute("UPDATE users SET email = 'pat@example.com', email_verified = TRUE WHERE username = %s", (username,))
    mails = []

    def capture(to_emails, subject, body, **kwargs):
        mails.append({"to": to_emails, "subject": subject, "body": body})
        return len(to_emails)

    for mod in ("routes", "notices", "status.changes", "inspections.visits", "messages", "renewals.renewing"):
        monkeypatch.setattr(f"app.modules.permits.{mod}.send_direct_email", capture)
    return mails


def _apply(client, admin, *, type_fields=None, fee="", **fields):
    tag = uuid.uuid4().hex[:8]
    ptype = admin.post("/api/permits/admin/types", json={"name": f"Type {tag}", **(type_fields or {})})
    assert ptype.status_code == 201, ptype.text
    use = admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype.json()["id"], "name": f"Use {tag}", "fee_amount": fee})
    assert use.status_code == 201, use.text
    res = client.post("/api/permits", json={
        "permit_type_id": ptype.json()["id"], "permit_use_id": use.json()["id"], "applicant_name": "Pat Builder",
        "applicant_email": "pat@example.com", "property_address": f"{tag} Elm St", "accepted_terms": True, **fields,
    })
    assert res.status_code == 201, res.text
    return res.json()


def _ok(res):
    assert res.status_code in (200, 201), res.text
    return res.json()


def _ask_for_changes(admin, permit, message="Show the setback from the lake."):
    step = permit["workflow_steps"][0]["id"]
    return _ok(admin.patch(
        f"/api/permits/{permit['id']}/workflow/{step}",
        json={"status": "revisions_required", "applicant_message": message, "notes": "Neighbor complained before"},
    ))


def test_applicant_is_told_what_to_change_but_not_the_internal_note(admin_client, applicant_client, sent):
    permit = _apply(applicant_client, admin_client)
    sent.clear()
    _ask_for_changes(admin_client, permit)
    [mail] = [m for m in sent if m["to"] == ["pat@example.com"]]
    assert "Show the setback from the lake." in mail["body"] and "Neighbor" not in mail["body"]
    seen = _ok(applicant_client.get(f"/api/permits/{permit['id']}"))
    assert (seen["status"], seen["review_notes"]) == ("needs_info", "Show the setback from the lake.")
    assert "Neighbor" not in str(seen)


def test_status_email_carries_the_reason_for_needs_info(admin_client, applicant_client, sent):
    permit = _apply(applicant_client, admin_client)
    sent.clear()
    _ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "needs_info", "review_notes": "Add a site plan."}))
    assert any("Add a site plan." in m["body"] for m in sent if m["to"] == ["pat@example.com"])


def test_applicant_corrects_adds_a_document_and_sends_back(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client, project_description="Deck")
    url = f"/api/permits/{permit['id']}"
    assert applicant_client.patch(f"{url}/draft", json={"project_description": "Early"}).status_code == 400
    _ok(agree(admin_client, "PATCH", url, json={"parcel_verified": True}))
    _ask_for_changes(admin_client, permit)

    upload = applicant_client.post(f"{url}/documents", data={"doc_category": "Site Plan"}, files={"file": ("plan.pdf", small_pdf(), "application/pdf")})
    assert _ok(upload)["status"] == "needs_info"
    edited = _ok(applicant_client.patch(f"{url}/draft", json={"project_description": "Deck, 12 ft from the lake", "property_address": "9 New St"}))
    assert edited["status"] == "needs_info"
    back = _ok(applicant_client.post(f"{url}/resubmit"))
    assert (back["status"], back["workflow_steps"][0]["status"]) == ("under_review", "in_progress")

    staff = _ok(admin_client.get(url))
    [entry] = [e for e in staff["activity_log"] if e["action"] == "Application Corrected"]
    assert "Project Description: Deck -> Deck, 12 ft from the lake" in entry["note"]
    assert staff["parcel_verified"] is False
    assert applicant_client.patch(f"{url}/draft", json={"project_description": "Late"}).status_code == 400
    assert applicant_client.post(f"{url}/resubmit").status_code == 400


@pytest.mark.parametrize("move", ["resubmit", "resume", "new_notes"])
def test_an_answered_request_leaves_the_permit(admin_client, applicant_client, move):
    permit = _apply(applicant_client, admin_client)
    url = f"/api/permits/{permit['id']}"
    _ok(admin_client.patch(url, json={"status": "needs_info", "review_notes": "Please add plans."}))
    if move == "resubmit":
        _ok(applicant_client.patch(f"{url}/draft", json={"project_description": "With plans"}))
        _ok(applicant_client.post(f"{url}/resubmit"))
    else:
        notes = {"review_notes": "Plans received."} if move == "new_notes" else {}
        _ok(admin_client.patch(url, json={"status": "under_review", **notes}))
    after = _ok(admin_client.get(url))
    assert after["review_notes"] == ("Plans received." if move == "new_notes" else "")
    closed = [e["note"] for e in after["activity_log"] if e["action"] == "Change Request Closed"]
    assert closed == ([] if move == "new_notes" else ["Please add plans."])


def test_notes_stay_until_a_request_for_changes_is_answered(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client)
    url = f"/api/permits/{permit['id']}"
    _ok(admin_client.patch(url, json={"review_notes": "Looks complete."}))
    assert _ok(admin_client.patch(url, json={"project_name": "Deck"}))["review_notes"] == "Looks complete."
    _ok(admin_client.patch(url, json={"status": "needs_info", "review_notes": "Add plans."}))
    assert _ok(admin_client.patch(url, json={"project_name": "Porch"}))["review_notes"] == "Add plans."
    _ok(admin_client.patch(url, json={"review_notes": ""}))
    after = _ok(admin_client.patch(url, json={"status": "under_review"}))
    assert [e for e in after["activity_log"] if e["action"] == "Change Request Closed"] == []


def test_a_denial_keeps_what_was_asked_for(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client)
    url = f"/api/permits/{permit['id']}"
    _ok(admin_client.patch(url, json={"status": "needs_info", "review_notes": "Please add plans."}))
    assert _ok(agree(admin_client, "PATCH", url, json={"status": "denied"}))["review_notes"] == "Please add plans."


def test_a_denial_says_why(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client)
    url = f"/api/permits/{permit['id']}"
    refused = agree(admin_client, "PATCH", url, json={"status": "denied"})
    assert refused.status_code in (400, 422) and "reason for the denial" in refused.text, refused.text
    assert _ok(agree(admin_client, "PATCH", url, json={"status": "denied", "review_notes": "Too close to the lake."}))["status"] == "denied"


def _add_photo(client, url):
    return client.post(f"{url}/documents", data={"doc_category": "Other"}, files={"file": ("photo.pdf", small_pdf(), "application/pdf")})


@pytest.mark.parametrize("asked", ["on a step", "by status"])
def test_an_unchanged_application_is_not_sent_back(admin_client, applicant_client, asked):
    permit = _apply(applicant_client, admin_client, project_description="Deck")
    sql("UPDATE permit_uses SET requires_plans = TRUE WHERE id = %s", permit["permit_use_id"])
    url = f"/api/permits/{permit['id']}"
    # What was sent before the city asked is not an answer.
    _ok(_add_photo(applicant_client, url))
    _ok(applicant_client.post(f"{url}/messages", json={"body": "Here it is"}))

    def ask():
        if asked == "on a step":
            _ask_for_changes(admin_client, permit, "Show the setback.")
        else:
            _ok(admin_client.patch(url, json={"status": "needs_info", "review_notes": "Show the setback."}))

    def refused():
        res = applicant_client.post(f"{url}/resubmit")
        assert res.status_code == 409, res.text
        return res.json()["detail"]

    ask()
    _ok(applicant_client.patch(f"{url}/draft", json={"project_description": "Deck"}))  # saved, with the same answer
    _ok(admin_client.post(f"{url}/messages", json={"body": "Any news?"}))  # the city's words answer nothing
    # Nor does something else that the applicant did.
    sql("INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "SELECT permit_id, 'Fee Paid', actor_username, '' FROM permit_activity_log WHERE permit_id = %s AND action = 'Submitted'", permit["id"])
    [missing] = _ok(applicant_client.get(url))["missing_documents"]
    assert refused() == (
        f"Nothing has changed since the city asked for changes. Still needed: Show the setback.; {missing}\n"
        "Edit the application, add a document, or send the city a message. Then send it back.")
    assert _ok(admin_client.get(url))["status"] == "needs_info"
    _ok(_add_photo(applicant_client, url))
    assert _ok(applicant_client.post(f"{url}/resubmit"))["status"] == "under_review"
    ask()
    refused()  # each request needs its own answer


def test_a_request_without_words_names_nothing_still_needed(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client)
    _ask_for_changes(admin_client, permit, "")
    res = applicant_client.post(f"/api/permits/{permit['id']}/resubmit")
    assert res.status_code == 409 and "Still needed" not in res.json()["detail"]


def test_staff_may_send_an_application_back_to_review_as_it_is(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client)
    _ask_for_changes(admin_client, permit)
    assert _ok(admin_client.post(f"/api/permits/{permit['id']}/resubmit"))["status"] == "under_review"


def test_a_question_does_not_send_the_application_back(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client)
    url = f"/api/permits/{permit['id']}"
    _ask_for_changes(admin_client, permit)
    asked = _ok(applicant_client.post(f"{url}/messages", json={"body": "How far from the lake?"}))
    assert (asked["status"], asked["workflow_steps"][0]["status"]) == ("needs_info", "revisions_required")
    assert _ok(applicant_client.post(f"{url}/resubmit"))["status"] == "under_review"


def test_corrections_cannot_change_the_permit_type_or_drop_required_answers(admin_client, applicant_client):
    permit, other = _apply(applicant_client, admin_client, fee="$50.00"), _apply(applicant_client, admin_client)
    url = f"/api/permits/{permit['id']}"
    _ask_for_changes(admin_client, permit)
    change = {"permit_type_id": other["permit_type_id"], "permit_use_id": other["permit_use_id"]}
    assert applicant_client.patch(f"{url}/draft", json=change).status_code == 409
    assert _ok(applicant_client.patch(f"{url}/draft", json={"property_address": ""}))["fee_amount"] == "$50.00"
    assert applicant_client.post(f"{url}/resubmit").status_code == 400


def test_other_residents_cannot_edit_or_send_back(admin_client, applicant_client):
    permit = _apply(admin_client, admin_client)
    _ask_for_changes(admin_client, permit)
    assert applicant_client.patch(f"/api/permits/{permit['id']}/draft", json={"project_description": "x"}).status_code == 403
    assert applicant_client.post(f"/api/permits/{permit['id']}/resubmit").status_code == 403


def test_approval_email_asks_for_payment_once(admin_client, applicant_client, sent):
    permit = _apply(applicant_client, admin_client, fee="$75.00")
    sent.clear()
    _ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "approved"}))
    [mail] = [m for m in sent if m["to"] == ["pat@example.com"]]
    assert "Amount due: $75.00" in mail["body"]


def test_approval_email_names_the_escrow_still_owed(admin_client, applicant_client, sent):
    permit = _apply(applicant_client, admin_client)
    use = {"escrow_cents": 50000}
    _ok(admin_client.patch(f"/api/permits/admin/uses/{permit['permit_use_id']}", json=use))
    again = _ok(applicant_client.post("/api/permits", json={
        "permit_type_id": permit["permit_type_id"], "permit_use_id": permit["permit_use_id"], "applicant_name": "Pat Builder",
        "applicant_email": "pat@example.com", "property_address": "2 Escrow Ct", "accepted_terms": True,
    }))
    sent.clear()
    _ok(admin_client.patch(f"/api/permits/{again['id']}", json={"status": "approved"}))
    [mail] = [m for m in sent if m["to"] == ["pat@example.com"]]
    assert "escrow deposit of $500.00" in mail["body"]


AUTO = {"pricing_mode": "fixed_instant", "base_fee_cents": 4000, "auto_issue_on_payment": True}


@pytest.mark.parametrize("type_fields, fields, status, reason", [
    ({}, {}, "issued", ""),
    ({"workflow_template": [{"step_name": "Plumbing Review"}]}, {}, "submitted", "Plumbing Review"),
    ({}, {"contractor_name": "Unknown Plumbing", "contractor_license": "NOPE-1"}, "submitted", "registry"),
])
def test_payment_does_not_skip_a_review_the_city_set_up(admin_client, applicant_client, type_fields, fields, status, reason):
    permit = _apply(applicant_client, admin_client, type_fields={**AUTO, **type_fields}, **fields)
    paid = _ok(admin_client.post(f"/api/permits/{permit['id']}/fees", json={"entry_type": "payment", "description": "Check", "amount_dollars": 40}))
    assert paid["status"] == status
    held = [e["note"] for e in paid["activity_log"] if e["action"] == "Auto-Issue Held"]
    assert (reason in held[0]) if reason else not held
    if status == "issued":
        assert {s["status"] for s in paid["workflow_steps"]} == {"na"}


def test_payment_alone_does_not_issue_a_permit_with_missing_documents(admin_client, applicant_client, sent):
    permit = _apply(applicant_client, admin_client, type_fields=AUTO)
    sql("UPDATE permit_uses SET requires_plans = TRUE WHERE id = %s", permit["permit_use_id"])
    sent.clear()
    pay = {"entry_type": "payment", "description": "Check", "amount_dollars": 40}
    paid = _ok(agree(admin_client, "POST", f"/api/permits/{permit['id']}/fees", json=pay))
    assert (paid["status"], paid["payment_status"]) == ("submitted", "paid")
    [missing] = paid["missing_documents"]
    assert [missing in e["note"] for e in paid["activity_log"] if e["action"] == "Auto-Issue Held"] == [True]
    _ok(agree(admin_client, "POST", f"/api/permits/{permit['id']}/fees", json={**pay, "amount_dollars": 1}))
    [mail] = [m for m in sent if "documents needed" in m["subject"]]
    assert mail["to"] == ["pat@example.com"] and missing in mail["body"]


def test_export_of_permits_needing_city_action(admin_client):
    waiting, open_permit = _apply(admin_client, admin_client), _apply(admin_client, admin_client)
    _ask_for_changes(admin_client, waiting)
    exported = admin_client.get("/api/permits/export.csv?status=needs_action").text
    assert open_permit["permit_number"] in exported and waiting["permit_number"] not in exported


def test_sending_one_permit_back_leaves_another_permits_request(admin_client, applicant_client):
    waiting, answered = _apply(applicant_client, admin_client), _apply(applicant_client, admin_client)
    for permit, notes in ((waiting, "Add a site plan."), (answered, "Show the setback.")):
        _ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "needs_info", "review_notes": notes}))

    # A change to one permit does not answer for the other.
    _ok(applicant_client.patch(f"/api/permits/{answered['id']}/draft", json={"project_description": "10 ft setback"}))
    assert applicant_client.post(f"/api/permits/{waiting['id']}/resubmit").status_code == 409
    _ok(applicant_client.post(f"/api/permits/{answered['id']}/resubmit"))

    assert _ok(admin_client.get(f"/api/permits/{waiting['id']}"))["review_notes"] == "Add a site plan."
    log = _ok(admin_client.get(f"/api/permits/{answered['id']}"))["activity_log"]
    assert [e["note"] for e in log if e["action"] == "Change Request Closed"] == ["Show the setback."]
