"""Permit, complaint and records-response files: nobody's upload is refused, staff are told what is wrong, and nothing more."""

import pytest

from tests.features.documents.test_stored_pdf_repair import AUDIT, text_pdf
from tests.support.complaints import file_complaint
from tests.support.payments import clerk, make_permit, ok, sql, uid
from tests.support.permits import make_contractor, sign_up
from tests.support.questions import agree

UNTAGGED = "It has no tags"
KINDS = ["permit_document", "property_survey", "contractor_document", "complaint_document", "records_response"]


def send(client, url, name="plan.pdf", raw=None, **data):
    return client.post(url, data=data, files={"file": (name, raw or text_pdf(), "application/pdf")})


@pytest.fixture()
def resident(api_app):
    return sign_up(api_app)


@pytest.fixture()
def files(admin_client, resident) -> dict[str, tuple[int, str]]:
    """One private file of each kind: its number, and where staff check it. Residents send what they may send."""
    sql("UPDATE pdf_accessibility_settings SET publish_policy = 'strict'")
    permit = make_permit(admin_client, resident)
    ok(send(resident, f"/api/permits/{permit['id']}/documents"), 201)
    complaint = file_complaint(resident)
    ok(send(resident, f"/api/complaints/{complaint['id']}/documents", upload_token=complaint.get("upload_token", "")))
    parcel = ok(admin_client.post("/api/permits/parcels", json={"parcel_id": f"P-{uid()}", "address": "1 Elm St"}), 201)
    ok(send(admin_client, f"/api/permits/parcels/{parcel['id']}/surveys", "survey.pdf"), 201)
    contractor = make_contractor(admin_client)
    ok(send(admin_client, f"/api/permits/contractors/{contractor['id']}/documents", "coi.pdf"), 201)
    request = ok(admin_client.post("/api/records/requests/public", json={"subject": "Roads", "description": "Road bids"}), 201)
    req = sql("SELECT id FROM public_records_requests WHERE request_number = %s", request["request_number"])[0]
    answer = {"file": ("answer.pdf", text_pdf(), "application/pdf")}
    ok(agree(admin_client, "POST", f"/api/records/requests/{req}/fulfillment-file", files=answer))

    doc = sql("SELECT max(id) FROM permit_documents")[0]
    survey = sql("SELECT max(id) FROM property_surveys")[0]
    paper = sql("SELECT max(id) FROM contractor_documents")[0]
    attached = sql("UPDATE complaint_documents SET pending_review = FALSE RETURNING id")[0]  # staff have looked at it
    return {
        "permit_document": (doc, f"/api/permits/{permit['id']}/documents/{doc}/accessibility"),
        "property_survey": (survey, f"/api/permits/surveys/{survey}/accessibility"),
        "contractor_document": (paper, f"/api/permits/contractors/{contractor['id']}/documents/{paper}/accessibility"),
        "complaint_document": (attached, f"/api/complaints/documents/{attached}/accessibility"),
        "records_response": (req, ""),
    }


def test_staff_are_told_what_is_wrong_and_residents_are_not_asked(admin_client, resident, files):
    for kind, (_, url) in files.items():
        if url:
            assert any(p.startswith(UNTAGGED) for p in ok(admin_client.get(url))["problems"]), kind
            assert resident.get(url).status_code == 403, kind


def test_the_audit_screen_lists_them_as_checked_only(admin_client, files):
    items = ok(admin_client.get(AUDIT))["items"]
    assert {(i["source_type"], i["source_id"]) for i in items} == {(kind, number) for kind, (number, _) in files.items()}
    assert all(i["check_only"] and not i["compliant"] for i in items)


@pytest.mark.parametrize("kind", KINDS)
def test_a_private_file_cannot_be_changed_or_published(admin_client, files, kind):
    number = files[kind][0]
    for res in (
        admin_client.put(f"/api/pdf/companions/{kind}/{number}", json={"title": "Web", "html_content": "<p>Water</p>"}),
        admin_client.put(f"/api/pdf/triage/{kind}/{number}", json={"triage_status": "active"}),
        admin_client.post("/api/pdf/audit/remediate", json={"source_type": kind, "source_id": number}),
        admin_client.get(f"{AUDIT}/{kind}/{number}/file"),
        admin_client.get(f"{AUDIT}/{kind}/{number}/html"),
    ):
        assert res.status_code == 400 and "only checked" in res.json()["detail"], res.text


def test_a_residents_file_stays_with_those_who_may_see_who_complained_until_it_is_reviewed(admin_client, files):
    number, url = files["complaint_document"]
    ok(clerk("complaints.manage").get(url))
    sql("UPDATE complaint_documents SET pending_review = TRUE WHERE id = %s", number)
    assert clerk("complaints.manage").get(url).status_code == 403
    ok(clerk("complaints.manage", "complaints.view_private").get(url))
    assert "complaint_document" not in {i["source_type"] for i in ok(admin_client.get(AUDIT))["items"]}


def test_a_confidential_complaint_file_stays_with_those_who_may_see_it(admin_client, files):
    number, url = files["complaint_document"]
    sql("UPDATE complaint_documents SET is_confidential = TRUE WHERE id = %s", number)
    assert clerk("complaints.manage").get(url).status_code == 403
    ok(clerk("complaints.manage", "complaints.view_private").get(url))
    assert "complaint_document" not in {i["source_type"] for i in ok(admin_client.get(AUDIT))["items"]}


@pytest.mark.parametrize("permission", ["permits.manage", "complaints.manage", "records.manage"])
def test_staff_can_check_a_file_before_they_send_it(api_client, permission):
    res = ok(send(clerk(permission), "/api/pdf/check"))
    assert any(p.startswith(UNTAGGED) for p in res["problems"])


def test_a_word_file_can_be_checked_before_it_is_sent(admin_client):
    from tests.support.office import word

    res = ok(send(admin_client, "/api/pdf/check", "answer.docx", word(title="")))
    assert any("title" in p for p in res["problems"])
