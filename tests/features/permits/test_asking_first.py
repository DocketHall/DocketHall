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

"""What cannot be undone on a permit asks first, says what follows, and changes nothing until it is answered."""

import pytest

from app.values.dates import in_words
from tests.support.days import day
from tests.support.mail import collect, to
from tests.support.payments import make_bill, make_permit, ok, sql
from tests.support.pdf_files import small_pdf
from tests.support.permits import attach, make_contractor, permit_with_status, set_status
from tests.support.questions import agree

HOLDER = "holder@example.com"
PARCELS = "/api/permits/parcels"
TOLD = f"{HOLDER} was emailed."


def asked(res):
    """The title and reasons of the question that a request was answered with."""
    assert res.status_code == 409 and res.json().get("question"), res.text
    return res.json()["question"]["title"], res.json()["question"]["because"]


@pytest.fixture()
def permit(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET applicant_email = %s, applicant_email_set_by = 'admin' WHERE id = %s", HOLDER, permit["id"])
    return {**permit, "url": f"/api/permits/{permit['id']}"}


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def visit(admin, permit, kind="Framing", **over):
    body = {"inspection_type": kind, "scheduled_date": day(), **over}
    return ok(admin.post(f"{permit['url']}/inspections", json=body), 201)["inspections"][-1]


# ------------------------------------------------------------------ status


@pytest.mark.parametrize(("status", "verb", "news"), [
    ("denied", "Deny", "the denial and its reason"), ("withdrawn", "Withdraw", "that it was withdrawn"),
])
def test_ending_an_application_asks_and_names_what_is_lost(admin_client, permit, sent, status, verb, news):
    visit(admin_client, permit)
    visit(admin_client, permit, "Site", scheduled_date="2020-03-04", result="passed")
    sent.clear()
    body = {"status": status, "review_notes": "Too close to the lake."}
    title, because = asked(admin_client.patch(permit["url"], json=body))
    assert title == f"{verb} permit {permit['permit_number']}?"
    assert because[:2] == [f"{HOLDER} is emailed {news}.", "1 inspection still to come will be cancelled."]
    assert ok(admin_client.get(permit["url"]))["status"] == "submitted" and sent == []

    done = ok(agree(admin_client, "PATCH", permit["url"], json=body))
    assert (done["status"], done["told"]) == (status, TOLD)


def test_every_visit_still_to_come_is_counted(admin_client, permit):
    visit(admin_client, permit)
    visit(admin_client, permit, "Final")
    assert "2 inspections still to come will be cancelled." in asked(admin_client.patch(permit["url"], json={"status": "withdrawn"}))[1]


def test_the_question_says_who_must_be_told_by_hand_and_no_visits_when_there_are_none(admin_client, permit):
    sql("UPDATE permits SET applicant_email = '' WHERE id = %s", permit["id"])
    _, because = asked(admin_client.patch(permit["url"], json={"status": "withdrawn"}))
    assert because[0] == "No email address was given or confirmed, so tell them yourself."
    assert not any("still to come will be cancelled" in line for line in because)


def test_a_denial_without_a_reason_is_refused_before_anything_is_asked(admin_client, permit):
    res = admin_client.patch(permit["url"], json={"status": "denied"})
    assert res.status_code != 409 and "reason for the denial" in res.text


def test_an_ordinary_step_does_not_ask_and_says_who_was_emailed(admin_client, permit, sent):
    assert ok(admin_client.patch(permit["url"], json={"status": "under_review"}))["told"] == TOLD
    sql("UPDATE permits SET applicant_email = '', applicant_user_id = NULL WHERE id = %s", permit["id"])
    assert ok(admin_client.patch(permit["url"], json={"status": "needs_info", "review_notes": "Add a plan."}))["told"] == "No email address was given or confirmed, so tell them yourself."
    assert "told" not in ok(admin_client.patch(permit["url"], json={"project_description": "Smaller shed"}))


# ------------------------------------------------------------------ inspections


def test_cancelling_a_visit_asks_and_passing_one_does_not(admin_client, permit, sent):
    set_status(permit, "issued")
    planned = visit(admin_client, permit)
    url = f"{permit['url']}/inspections/{planned['id']}"
    title, because = asked(admin_client.patch(url, json={"result": "cancelled"}))
    assert title == f"Cancel the Framing inspection on {in_words(day())} for permit {permit['permit_number']}?"
    assert because == [f"{HOLDER} is emailed that it is cancelled."]
    done = ok(agree(admin_client, "PATCH", url, json={"result": "cancelled"}))
    assert (done["inspections"][-1]["result"], done["told"]) == ("cancelled", TOLD)
    # Saying it again is no change, so there is nothing to ask.
    ok(admin_client.patch(url, json={"result": "cancelled"}))
    assert "told" not in ok(admin_client.patch(url, json={"notes": "Gate is locked"}))


def test_removing_a_visit_asks_and_says_who_hears_of_it(admin_client, permit, sent):
    set_status(permit, "issued")
    coming, made = visit(admin_client, permit), visit(admin_client, permit, "Footing", scheduled_date="2020-03-04", result="passed")
    sent.clear()
    _, because = asked(admin_client.delete(f"{permit['url']}/inspections/{coming['id']}"))
    assert f"{HOLDER} is emailed that it is cancelled." in because and because[-1] == "This cannot be undone."
    _, because = asked(admin_client.delete(f"{permit['url']}/inspections/{made['id']}"))
    assert not any("emailed" in line for line in because)
    assert len(ok(admin_client.get(permit["url"]))["inspections"]) == 2 and sent == []
    assert ok(agree(admin_client, "DELETE", f"{permit['url']}/inspections/{coming['id']}"))["told"] == TOLD
    assert "told" not in ok(agree(admin_client, "DELETE", f"{permit['url']}/inspections/{made['id']}"))


def test_approving_an_as_built_drawing_asks_and_sending_it_back_does_not(admin_client, permit, sent):
    set_status(permit, "issued")
    sql("UPDATE permits SET as_built_status = 'under_review' WHERE id = %s", permit["id"])
    ok(attach(admin_client, permit, "As-Built"), 201)
    review = f"{permit['url']}/as-built/review"
    title, _ = asked(admin_client.post(review, json={"action": "approve"}))
    assert title == f"Approve the as-built drawing of permit {permit['permit_number']}?"
    assert ok(admin_client.get(permit["url"]))["as_built_status"] == "under_review"
    assert ok(admin_client.post(review, json={"action": "request_revisions", "notes": "Add levels."}))["told"] == TOLD
    assert ok(agree(admin_client, "POST", review, json={"action": "approve"}))["as_built_status"] == "approved"
    news = [(m["subject"], m["body"]) for m in to(sent, HOLDER) if "As-Built" in m["subject"]]
    assert ["Revisions Requested" in subject for subject, _ in news] == ["The city needs changes" in body for _, body in news] == [True, False]
    assert "As-Built Approved" in news[1][0] and "The city approved" in news[1][1]


# ------------------------------------------------------------------ deleting


def test_deleting_a_permit_offers_staff_another_way_and_applicants_none(admin_client, applicant_client, permit):
    title, because = asked(admin_client.delete(permit["url"]))
    assert title == f"Delete permit {permit['permit_number']}?" and any("Withdrawn or Closed" in line for line in because)
    draft = permit_with_status(admin_client, applicant_client, "draft")
    title, because = asked(applicant_client.delete(f"/api/permits/{draft['id']}"))
    assert title == f"Delete draft {draft['permit_number']}?" and not any("Withdrawn" in line for line in because)
    assert because[-1] == "This cannot be undone."


def test_what_hangs_on_a_permit_is_deleted_only_after_an_answer(admin_client, permit):
    file = ok(attach(admin_client, permit), 201)["documents"][-1]
    step = sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])[0]
    for path, kept in ((f"documents/{file['id']}", "documents"), (f"workflow/{step}", "workflow_steps")):
        before = len(ok(admin_client.get(permit["url"]))[kept])
        asked(admin_client.delete(f"{permit['url']}/{path}"))
        assert len(ok(admin_client.get(permit["url"]))[kept]) == before
        assert len(ok(agree(admin_client, "DELETE", f"{permit['url']}/{path}"))[kept]) == before - 1


def test_what_hangs_on_another_permit_is_neither_asked_about_nor_deleted(admin_client, applicant_client, permit):
    file = ok(attach(admin_client, permit), 201)["documents"][-1]["id"]
    inspection = visit(admin_client, permit)["id"]
    step = sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])[0]
    other = make_permit(admin_client, applicant_client)
    for path in (f"documents/{file}", f"workflow/{step}", f"inspections/{inspection}"):
        assert "question" not in admin_client.delete(f"/api/permits/{other['id']}/{path}").json()
    left = ok(admin_client.get(permit["url"]))
    assert file in [d["id"] for d in left["documents"]] and step in [s["id"] for s in left["workflow_steps"]]
    assert [i["id"] for i in left["inspections"]] == [inspection]


def test_deleting_a_category_says_how_many_items_go_with_it(admin_client):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Docks"}), 201)["id"]
    url = f"/api/permits/admin/types/{kind}"
    assert not any("Deleted with it" in line for line in asked(admin_client.delete(url))[1])
    item = ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind, "name": "Pier"}), 201)["id"]
    other = ok(admin_client.post("/api/permits/admin/types", json={"name": "Signs"}), 201)["id"]
    ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": other, "name": "Banner"}), 201)
    assert "Deleted with it: 1 item." in asked(admin_client.delete(url))[1]
    assert asked(admin_client.delete(f"/api/permits/admin/uses/{item}"))[0] == "Delete the item Pier?"
    ok(agree(admin_client, "DELETE", url))


# ------------------------------------------------------------------ properties


@pytest.mark.parametrize("typed", ["P-1", "p-1"])
def test_confirming_a_property_says_what_the_applicant_will_see(admin_client, permit, typed):
    for number in ("P-1", "P-2"):
        parcel = ok(admin_client.post(PARCELS, json={"parcel_id": number, "address": "1 Elm St"}), 201)
        ok(admin_client.post(f"{PARCELS}/{parcel['id']}/surveys", data={"survey_type": "boundary"},
                             files={"file": ("survey.pdf", small_pdf(), "application/pdf")}), 201)
    ok(admin_client.patch(permit["url"], json={"parcel_id": typed}))
    title, because = asked(admin_client.patch(permit["url"], json={"parcel_verified": True}))
    assert title == f"Confirm the property of permit {permit['permit_number']}?" and "On file now: 1." in because[0]
    assert ok(admin_client.get(permit["url"]))["parcel_verified"] is False
    assert ok(agree(admin_client, "PATCH", permit["url"], json={"parcel_verified": True}))["parcel_verified"] is True
    ok(admin_client.patch(permit["url"], json={"parcel_verified": True}))
    ok(admin_client.patch(permit["url"], json={"parcel_verified": False}))


# ------------------------------------------------------------------ many at once


@pytest.mark.parametrize(("path", "header", "table"), [
    ("parcels", "parcel_id,address", "permit_parcels"),
    ("contractors", "license_number,business_name", "contractor_licenses"),
])
def test_an_import_says_what_it_adds_changes_and_leaves_out(admin_client, path, header, table):
    def send(client, *rows):
        return client("POST", f"/api/permits/{path}/import-csv", files={"file": ("a.csv", "\n".join([header, *rows]), "text/csv")})

    ok(send(lambda *a, **k: agree(admin_client, *a, **k), "N-1,Ash"))
    title, because = asked(send(admin_client.request, "n-1,Ash and Sons", "N-2,Birch", "N-3,Cedar", ",No number"))
    assert title.startswith("Import 3 ") and because[:3] == [
        "New: 2.", "Already on file: 1. What the file says replaces their details.",
        "Rows left out because something in them is wrong: 1.",
    ]
    assert sql(f"SELECT count(*) FROM {table}") == (1,)
    done = ok(send(lambda *a, **k: agree(admin_client, *a, **k), "n-1,Ash and Sons", "N-2,Birch", "N-3,Cedar", ",No number"))
    assert (done["imported"], done["skipped"]) == (3, 1)
    assert ok(send(admin_client.request, ",No number"))["imported"] == 0
    # As many new ones as changed ones.
    assert asked(send(admin_client.request, "N-1,Ash", "N-4,Date"))[0].startswith("Import 2 ")


def test_an_import_of_past_permits_keeps_nothing_without_an_answer(admin_client):
    file = {"file": ("a.csv", "permit_number,applicant_name,fee_amount\nOLD-1,Pat,$10.00\n", "text/csv")}
    assert asked(admin_client.post("/api/permits/import-csv", files=file))[0] == "Import 1 permit?"
    assert sql("SELECT (SELECT count(*) FROM permits), (SELECT count(*) FROM permit_fee_entries)") == (0, 0)
    assert ok(agree(admin_client, "POST", "/api/permits/import-csv", files=file))["imported"] == 1


# ------------------------------------------------------------------ contractors


def contractor(admin, **over):
    body = {"license_number": "L-1", "business_name": "Oakridge Builders", "email": "oak@example.com", **over}
    made = ok(admin.post("/api/permits/contractors", json=body), 201)
    return made, f"/api/permits/contractors/{made['id']}"


def test_stopping_a_contractor_asks_and_allowing_one_does_not(admin_client, applicant_client, permit):
    made, url = contractor(admin_client)
    decided, elsewhere = (make_permit(admin_client, applicant_client) for _ in range(2))
    set_status(decided, "issued")
    for each in (permit, decided):
        sql("UPDATE permits SET contractor_id = %s WHERE id = %s", made["id"], each["id"])
    sql("UPDATE permits SET contractor_id = %s WHERE id = %s", contractor(admin_client, license_number="L-9")[0]["id"], elsewhere["id"])
    title, because = asked(admin_client.patch(url, json={"status": "suspended"}))
    assert title == "Suspend the registration of Oakridge Builders (L-1)?"
    assert because == ["Permits still waiting for a decision that name this contractor: 1. They are held back.", "The contractor is not emailed."]
    ok(agree(admin_client, "PATCH", url, json={"status": "suspended"}))
    ok(admin_client.patch(url, json={"status": "suspended", "notes": "Called"}))
    title, because = asked(admin_client.patch(url, json={"status": "revoked"}))
    assert title.startswith("Revoke ") and any("bills are waived" in line for line in because)
    ok(agree(admin_client, "PATCH", url, json={"status": "revoked"}))
    ok(admin_client.patch(url, json={"status": "suspended"}))  # nothing more is stopped
    ok(admin_client.patch(url, json={"status": "active"}))


def test_a_file_of_another_contractor_is_neither_asked_about_nor_deleted(admin_client):
    made, url = contractor(admin_client)
    _, other = contractor(admin_client, license_number="L-2")
    file = sql("INSERT INTO contractor_documents (contractor_id, filename, object_key) VALUES (%s, 'coi.pdf', 'coi.pdf') RETURNING id", made["id"])[0]
    assert admin_client.delete(f"{other}/documents/{file}").status_code == 404
    assert asked(admin_client.delete(f"{url}/documents/{file}"))[0] == "Delete the file coi.pdf?"
    assert sql("SELECT count(*) FROM contractor_documents WHERE id = %s", file) == (1,)
    ok(agree(admin_client, "DELETE", f"{url}/documents/{file}"))
    assert sql("SELECT count(*) FROM contractor_documents WHERE id = %s", file) == (0,)


@pytest.mark.parametrize(("path", "table", "columns", "named"), [
    ("contractors", "contractor_licenses", "license_number, business_name", "Delete the registration of Two (license B)?"),
    ("parcels", "permit_parcels", "parcel_id, address", "Delete parcel B (Two)?"),
    ("compliance-programs", "recurring_compliance_programs", "program_type, property_address", "Delete the B program for Two?"),
])
def test_only_the_record_that_the_question_names_is_deleted(admin_client, path, table, columns, named):
    ids = [sql(f"INSERT INTO {table} ({columns}) VALUES (%s, %s) RETURNING id", *row)[0] for row in (("A", "One"), ("B", "Two"), ("C", "Three"))]
    url = f"/api/permits/{path}/{ids[1]}"
    assert asked(admin_client.delete(url))[0] == named
    ok(agree(admin_client, "DELETE", url))
    assert sql(f"SELECT array_agg(id ORDER BY id) FROM {table}") == ([ids[0], ids[2]],)


def test_approving_a_contractor_says_whether_they_were_emailed(admin_client, sent):
    _, url = contractor(admin_client, status="pending")
    assert ok(admin_client.patch(url, json={"status": "active"}))["told"] == "oak@example.com was emailed."
    assert "told" not in ok(admin_client.patch(url, json={"notes": "Called"}))
    _, url = contractor(admin_client, license_number="L-2", status="pending", email="")
    assert ok(admin_client.patch(url, json={"status": "active"}))["told"] == "No email address was given or confirmed, so tell them yourself."


def test_a_contractor_is_warned_before_their_approval_is_lost(admin_client, applicant_client):
    mine = "/api/permits/contractors/mine"
    made = ok(applicant_client.post(mine, json={"license_number": "L-7", "business_name": "Ash Homes"}), 201)["contractor"]
    # Still pending: there is no approval to lose.
    ok(applicant_client.patch(mine, json={"insurance_carrier": "Shield Mutual"}))
    ok(admin_client.patch(f"/api/permits/contractors/{made['id']}", json={"status": "active"}))
    ok(applicant_client.patch(mine, json={"phone": "555-555-0100"}))
    assert asked(applicant_client.patch(mine, json={"insurance_carrier": "Harbor Insurance"}))[0] == "Send these changes for review?"
    coi = {"file": ("coi.pdf", small_pdf(), "application/pdf")}
    assert asked(applicant_client.post(f"{mine}/coi", files=coi))[0] == "Send this insurance certificate for review?"
    assert ok(applicant_client.get(mine))["contractor"]["status"] == "active"
    assert ok(agree(applicant_client, "POST", f"{mine}/coi", files=coi), 201)["contractor"]["status"] == "pending"


# ------------------------------------------------------------------ renewing


def test_renewing_asks_with_the_price_of_today(admin_client, applicant_client):
    license_ = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permit_uses SET fee_amount_cents = 7500 WHERE id = %s", license_["permit_use_id"])
    title, because = asked(applicant_client.post(f"/api/permits/{license_['id']}/renew"))
    assert title == f"Renew permit {license_['permit_number']}?" and "Its listed fee is $75.00." in because
    assert sql("SELECT count(*) FROM permits") == (1,)
    ok(agree(applicant_client, "POST", f"/api/permits/{license_['id']}/renew"), 201)


@pytest.mark.parametrize("kind", ["compliance-programs", "contractors"])
def test_deleting_names_the_renewal_bills_left_to_pay(admin_client, kind):
    from app.modules.permits.renewals.bills import contractor_bill_start, program_bill_start

    if kind == "contractors":
        made, start = make_contractor(admin_client), contractor_bill_start
    else:
        made, start = ok(admin_client.post(
            "/api/permits/compliance-programs", json={"property_address": "8 Rental Rd"}), 201), program_bill_start
    for number, status in ((f"{start(made['id'])}2026", "paid"), (f"{start(made['id'])}2027", "unpaid"), (f"{start(made['id'] + 1)}2027", "unpaid")):
        bill = make_bill(admin_client, bill_type="license", reference_number=number)
        sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    asked = admin_client.delete(f"/api/permits/{kind}/{made['id']}")
    assert asked.status_code == 409, asked.text
    assert f"Still to be paid afterwards: {start(made['id'])}2027. Waive" in asked.json()["detail"]
