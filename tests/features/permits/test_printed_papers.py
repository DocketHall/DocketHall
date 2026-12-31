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


"""What printed permit papers say: who sent them, what happened, and nothing that is not so."""

import pytest

from app.modules.permits.documents.printed import last_inspection_text
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import pdf_text, permit_with_status
from tests.support.questions import agree
from tests.support.website import audits

CERTIFIED = "substantialcompliance"


def words(client, permit, paper):
    res = client.get(f"/api/permits/{permit['id']}/{paper}")
    assert res.status_code == 200, res.text
    return pdf_text(res.content)


def pages(client, permit, paper):
    import fitz

    res = client.get(f"/api/permits/{permit['id']}/{paper}")
    assert res.status_code == 200, res.text
    with fitz.open(stream=res.content, filetype="pdf") as doc:
        return [" ".join(page.get_text().split()) for page in doc]


def inspect(admin, permit, result, kind="Final"):
    body = {"inspection_type": kind, "result": result, "notes": "Handrail" if result in ("failed", "partial") else ""}
    ok(admin.post(f"/api/permits/{permit['id']}/inspections", json=body), 201)


@pytest.fixture
def office(admin_client):
    ok(admin_client.put("/api/branding", json={
        "city_title": "City of Oakridge", "office_address": "1 Town Sq\nOakridge", "office_phone": "651-555-0100"}))


# ------------------------------------------------------------------ the sender


def test_every_paper_starts_with_the_citys_name_address_and_phone(admin_client, applicant_client, office):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    inspect(admin_client, permit, "passed")
    for paper in ("pdf", "receipt", "certificate-of-occupancy"):
        assert pages(admin_client, permit, paper)[0].startswith("City of Oakridge 1 Town Sq · Oakridge · 651-555-0100"), paper


def test_an_office_phone_nobody_can_dial_is_refused(admin_client):
    assert admin_client.put("/api/branding", json={"office_phone": "call us"}).status_code == 422


# ------------------------------------------------------------------ certificates


@pytest.mark.parametrize("result", ["failed", None])
def test_a_manager_must_give_a_reason_and_the_certificate_does_not_say_the_work_passed(admin_client, applicant_client, result):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    inspect(admin_client, permit, "passed", "Framing")
    if result:
        inspect(admin_client, permit, result)
    else:
        sql("DELETE FROM permit_inspections WHERE permit_id = %s", permit["id"])
    url = f"/api/permits/{permit['id']}/certificate-of-occupancy"
    assert admin_client.get(f"{url}?force=true").status_code == 400
    assert admin_client.post(url).status_code == 409
    assert agree(applicant_client, "POST", url, reason="Let me in").status_code == 403
    assert audits("permits.certificate_override") == []

    assert ok(agree(admin_client, "POST", url, reason="Temporary use agreed"))["certificate_override_at"]
    (who, *_), = audits("permits.certificate_override")
    summary = sql("SELECT summary FROM core_audit_log WHERE action = 'permits.certificate_override'")[0]
    assert who == admin_client.get("/api/me").json()["username"] and "Temporary use agreed" in summary

    for reader in (admin_client, applicant_client):
        text = words(reader, permit, "certificate-of-occupancy")
        assert CERTIFIED not in text and "Completed&Passed" not in text
        assert "notsaythattheworkpassedinspection" in text
        assert ("Failed" in text) == bool(result)
    assert "Temporary use agreed" not in applicant_client.get(f"/api/permits/{permit['id']}").text


def test_once_every_inspection_passes_the_certificate_says_so(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    url = f"/api/permits/{permit['id']}/certificate-of-occupancy"
    ok(agree(admin_client, "POST", url, reason="Temporary use agreed"))
    inspect(admin_client, permit, "passed")
    assert CERTIFIED in words(applicant_client, permit, "certificate-of-occupancy")
    assert agree(admin_client, "POST", url, reason="Again").status_code == 409


def test_the_certificate_lists_the_inspections_that_passed(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    for result, notes in (("failed", "Roofleaks"), ("passed", "Roofrepaired")):
        ok(admin_client.post(f"/api/permits/{permit['id']}/inspections",
                             json={"inspection_type": "Final", "result": result, "notes": notes}), 201)
    text = words(applicant_client, permit, "certificate-of-occupancy")
    assert "Roofrepaired" in text and "Roofleaks" not in text


@pytest.mark.parametrize("inspections, state", [
    ([], "needs_reason"),
    ([("Final", "passed")], "passed"),
    ([("Final", "failed"), ("final ", "passed")], "passed"),
    ([("Final", "cancelled"), ("final ", "passed")], "passed"),
    ([("Final", "passed"), ("Final", "cancelled")], "passed"),
    ([("Framing", "passed"), ("Final", "cancelled")], "needs_reason"),
    ([("Final", "passed"), ("Final", "failed")], "needs_reason"),
    ([("Framing", "passed"), ("Final", "scheduled")], "needs_reason"),
])
def test_the_permit_tells_the_screens_whether_there_is_a_certificate(admin_client, applicant_client, inspections, state):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    for kind, result in inspections:
        inspect(admin_client, permit, result, kind)
    url = f"/api/permits/{permit['id']}"

    def told():
        return [c.get(url).json()["certificate_of_occupancy"] for c in (admin_client, applicant_client)]

    assert told() == [state, state]
    assert applicant_client.get(f"{url}/certificate-of-occupancy").status_code == (200 if state == "passed" else 400)
    if state == "needs_reason":
        ok(agree(admin_client, "POST", f"{url}/certificate-of-occupancy", reason="Temporary use agreed"))
        assert told() == ["override", "override"]
        assert applicant_client.get(f"{url}/certificate-of-occupancy").status_code == 200

    ok(admin_client.patch("/api/modules/admin/permits", json={"enabled": True, "features": {"inspections": False}}))
    assert told() == ["", ""]


def test_a_reinstated_permit_needs_its_cancelled_inspection_done(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    inspect(admin_client, permit, "passed", "Framing")
    inspect(admin_client, permit, "scheduled", "Final")
    url = f"/api/permits/{permit['id']}"
    ok(agree(admin_client, "POST", f"{url}/revoke", reason="Work differs from the plans"))
    ok(agree(admin_client, "POST", f"{url}/reinstate", reason="Plans corrected"))
    assert ok(admin_client.get(url))["certificate_of_occupancy"] == "needs_reason"
    refused = admin_client.get(f"{url}/certificate-of-occupancy")
    assert refused.status_code == 400 and "cancelled and not done again" in refused.json()["detail"], refused.text
    inspect(admin_client, permit, "passed", "Final")
    assert ok(admin_client.get(url))["certificate_of_occupancy"] == "passed"


def test_giving_a_reason_does_not_wait_for_work_on_another_permit(admin_client, applicant_client):
    from concurrent.futures import ThreadPoolExecutor

    import psycopg
    from app.db import conninfo

    permit, other = (permit_with_status(admin_client, applicant_client, "issued") for _ in range(2))
    url = f"/api/permits/{permit['id']}/certificate-of-occupancy"
    # The other permit is let go before the thread is waited for, so a failure cannot hang the test.
    with ThreadPoolExecutor(1) as thread, psycopg.connect(conninfo()) as someone_else:
        someone_else.execute("SELECT 1 FROM permits WHERE id = %s FOR UPDATE", (other["id"],))
        sent = thread.submit(agree, admin_client, "POST", url, reason="Temporary use agreed")
        assert sent.result(timeout=15).status_code == 200


def test_a_permit_that_is_not_issued_gets_no_certificate(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    assert permit["certificate_of_occupancy"] == ""
    assert agree(admin_client, "POST", f"/api/permits/{permit['id']}/certificate-of-occupancy", reason="Hurry").status_code == 400


# ------------------------------------------------------------------ hearing letters

HEARING = {
    "public_hearing_date": "2099-01-12", "hearing_time": "18:30", "hearing_place": "Council Chambers\n1 Town Sq",
    "hearing_comments_to": "planning@oakridge.example", "abutting_owners": [{"name": "Pat"}, {"name": "Sam"}],
}


def plan(admin, permit, **over):
    return agree(admin, "PATCH", f"/api/permits/{permit['id']}", json={"planning_data": {**HEARING, **over}})


def test_each_hearing_letter_says_when_where_and_where_to_write_and_starts_at_page_one(admin_client, applicant_client, office):
    permit = make_permit(admin_client, applicant_client)
    ok(plan(admin_client, permit))
    first, second, roster = pages(admin_client, permit, "neighbor-notices-pdf")
    for letter, name in ((first, "Pat"), (second, "Sam")):
        assert letter.startswith("City of Oakridge") and f"Dear {name}," in letter
        assert "Hearing: 12 Jan 2099, 6:30 PM Place: Council Chambers 1 Town Sq" in letter
        assert "Send written comments to: planning@oakridge.example" in letter
        assert letter.endswith("Page 1")
    assert roster.endswith("Page 1")


@pytest.mark.parametrize(("field", "label"), [
    ("public_hearing_date", "Public Hearing Date"), ("hearing_time", "Hearing Time"), ("hearing_place", "Hearing Place")])
def test_letters_are_not_printed_without_a_date_time_and_place(admin_client, applicant_client, field, label):
    permit = make_permit(admin_client, applicant_client)
    ok(plan(admin_client, permit, **{field: ""}))
    res = admin_client.get(f"/api/permits/{permit['id']}/neighbor-notices-pdf")
    assert res.status_code == 400 and label in res.json()["detail"]


def test_comments_go_to_the_office_unless_another_address_is_given(admin_client, applicant_client, office):
    permit = make_permit(admin_client, applicant_client)
    ok(plan(admin_client, permit, hearing_comments_to=""))
    assert "Send written comments to: 1 Town Sq Oakridge" in pages(admin_client, permit, "neighbor-notices-pdf")[0]
    ok(admin_client.put("/api/branding", json={"office_address": ""}))
    assert admin_client.get(f"/api/permits/{permit['id']}/neighbor-notices-pdf").status_code == 400


def test_a_hearing_time_must_be_a_time(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    assert plan(admin_client, permit, hearing_time="after dinner").status_code == 400


# ------------------------------------------------------------------ fees


def test_the_fee_paper_is_a_receipt_only_once_money_came_in(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$250.00")
    unpaid = pages(applicant_client, permit, "receipt")[0]
    assert "Fee Statement" in unpaid and "Receipt" not in unpaid and "Overall Payment Status Unpaid" in unpaid
    for amount, status in ((100, "Partly paid"), (150, "Paid")):
        ok(admin_client.post(f"/api/permits/{permit['id']}/fees", json={
            "entry_type": "payment", "description": "Check", "amount_dollars": amount}), 201)
        paper = pages(applicant_client, permit, "receipt")[0]
        assert "Payment Receipt" in paper and f"Overall Payment Status {status}" in paper
        assert f"({status})" in pages(applicant_client, permit, "pdf")[0]


# ------------------------------------------------------------------ the summary


def test_the_summary_keeps_typed_lines_and_prints_local_times(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE site_settings SET city_timezone = 'America/Denver'")
    sql("UPDATE permits SET project_description = E'First line\nSecond line', review_notes = E'Note one\nNote two', "
        "issued_at = '2027-01-13T01:05:00Z' WHERE id = %s", permit["id"])
    import fitz

    with fitz.open(stream=applicant_client.get(f"/api/permits/{permit['id']}/pdf").content, filetype="pdf") as doc:
        lines = [line.strip() for page in doc for line in page.get_text().splitlines()]
    assert {"First line", "Second line", "Note one", "Note two"} <= set(lines)
    assert "12 Jan 2027, 6:05 PM" in lines


@pytest.mark.parametrize(("expires", "shown"), [("2027-03-01", "Expires 1 Mar 2027"), (None, "Expires No expiration date")])
def test_the_printed_permit_says_when_it_expires(admin_client, applicant_client, expires, shown):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET expires_at = %s WHERE id = %s", expires, permit["id"])
    assert any(shown in page for page in pages(applicant_client, permit, "pdf"))


# ------------------------------------------------------------------ checking a printed paper


def test_anyone_with_the_printed_code_sees_only_number_address_and_status(admin_client, applicant_client, anon_client, monkeypatch):
    from app.modules.permits.documents import permit_pdf

    monkeypatch.setattr(permit_pdf, "resolve_tenant_base_url", lambda: "https://oakridge.example.com")
    permit = permit_with_status(admin_client, applicant_client, "issued")
    code = sql("SELECT verify_code FROM permits WHERE id = %s", permit["id"])[0]
    assert f"https://oakridge.example.com/api/permits/public/verify?code={code}" in words(applicant_client, permit, "pdf")
    res = anon_client.get("/api/permits/public/verify", params={"code": code})
    assert res.status_code == 200
    for shown in (permit["permit_number"], permit["property_address"], "Issued"):
        assert shown in res.text
    assert "Alex Applicant" not in res.text and permit["permit_type_name"] not in res.text


def test_each_permit_prints_its_own_code_and_none_without_a_site_address(admin_client, applicant_client, monkeypatch):
    from app.modules.permits.documents import permit_pdf

    permits = [permit_with_status(admin_client, applicant_client, "issued") for _ in range(2)]
    codes = [sql("SELECT verify_code FROM permits WHERE id = %s", permit["id"])[0] for permit in permits]
    monkeypatch.setattr(permit_pdf, "resolve_tenant_base_url", lambda: "https://oakridge.example.com")
    for permit, code in zip(permits, codes, strict=True):
        assert f"verify?code={code}" in words(applicant_client, permit, "pdf")
    monkeypatch.setattr(permit_pdf, "resolve_tenant_base_url", lambda: "")
    assert "verify?code=" not in words(applicant_client, permits[0], "pdf")


def test_a_compliance_certificate_can_be_checked_too(admin_client, anon_client):
    addresses = ("1 Main St", "2 Elm St")
    programs = [ok(admin_client.post("/api/permits/compliance-programs", json={"property_address": a, "owner_name": "Kim Owner"}), 201)
                for a in addresses]
    for program, address, other in zip(programs, addresses, reversed(addresses), strict=True):
        code = sql("SELECT verify_code FROM recurring_compliance_programs WHERE id = %s", program["id"])[0]
        text = anon_client.get("/api/permits/public/verify", params={"code": code}).text
        assert address in text and "Active" in text and other not in text and "Kim Owner" not in text
    assert anon_client.get("/api/permits/public/verify", params={"code": uid()}).status_code == 404


def test_a_draft_or_an_unknown_code_is_not_found(admin_client, applicant_client, anon_client):
    draft = permit_with_status(admin_client, applicant_client, "draft")
    permit_with_status(admin_client, applicant_client, "issued")  # a wrong code must not find this one
    code = sql("SELECT verify_code FROM permits WHERE id = %s", draft["id"])[0]
    for wrong in (code, uid(), "", draft["permit_number"]):
        assert anon_client.get("/api/permits/public/verify", params={"code": wrong}).status_code == 404


# ------------------------------------------------------------------ long tables


def _table_pages(rows):
    import fitz

    from app.pdf.ua import data_table_html, render_pdf_ua

    with fitz.open(stream=render_pdf_ua("Rows", data_table_html(["Name", "Notes"], rows)), filetype="pdf") as doc:
        return [page.get_text() for page in doc]


def test_a_table_row_stays_on_one_page():
    printed = _table_pages([[f"start{n}", "\n".join(["line"] * 6) + f"\nend{n}"] for n in range(30)])
    assert len(printed) > 1
    for n in range(30):
        assert [f"start{n}\n" in page for page in printed] == [f"end{n}\n" in page for page in printed]


def test_a_row_taller_than_a_page_is_still_printed_in_full():
    printed = _table_pages([["before", "x"], ["tall", "\n".join(f"line{n}." for n in range(150))], ["after", "x"]])
    text = "".join(printed)
    assert all(f"line{n}." in text for n in range(150)) and "before" in text and "after" in text


def test_a_certificate_issued_with_a_reason_ends_when_an_inspection_fails_later(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    url = f"/api/permits/{permit['id']}/certificate-of-occupancy"
    for result in ("failed", "partial"):
        ok(agree(admin_client, "POST", url, reason="Temporary use agreed"))
        assert applicant_client.get(url).status_code == 200
        inspect(admin_client, permit, result)
        assert applicant_client.get(url).status_code == 400, result
    ok(agree(admin_client, "POST", url, reason="Agreed again"))
    inspect(admin_client, permit, "scheduled", "Framing")
    assert applicant_client.get(url).status_code == 200
    visit = sql("SELECT max(id) FROM permit_inspections WHERE permit_id = %s", permit["id"])[0]
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{visit}", json={"result": "failed", "notes": "Handrail"}))
    assert applicant_client.get(url).status_code == 400


def test_only_a_new_bad_result_of_the_same_permit_ends_a_certificate_issued_with_a_reason(admin_client, applicant_client):
    def agreed(permit):
        return sql("SELECT certificate_override_at IS NOT NULL FROM permits WHERE id = %s", permit["id"])[0]

    permit, other = (permit_with_status(admin_client, applicant_client, "issued") for _ in range(2))
    inspect(admin_client, permit, "failed")
    for each in (permit, other):
        ok(agree(admin_client, "POST", f"/api/permits/{each['id']}/certificate-of-occupancy", reason="Temporary use agreed"))
    visit = sql("SELECT max(id) FROM permit_inspections WHERE permit_id = %s", permit["id"])[0]
    for change in ({"notes": "Rail is loose"}, {"result": "passed"}):
        ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{visit}", json=change))
        assert agreed(permit), change
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{visit}", json={"result": "failed", "notes": "Handrail"}))
    assert (agreed(permit), agreed(other)) == (False, True)


def test_what_an_applicant_wrote_is_not_printed_as_an_inspectors_words(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    asked = ok(applicant_client.post(f"/api/permits/{permit['id']}/inspections",
                                     json={"inspection_type": "Final", "notes": "Seconddwellingapproved"}), 201)
    [visit] = asked["inspections"]
    assert visit["notes"] == "From the applicant: Seconddwellingapproved"
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{visit['id']}", json={"result": "passed"}))
    assert "Seconddwelling" not in words(applicant_client, permit, "certificate-of-occupancy")


def test_an_owner_name_typed_by_an_applicant_does_not_become_a_property_record(admin_client, applicant_client):
    from app.db import pool
    from app.modules.permits.parcels.property_links import find_or_create_parcel_for_permit

    permit = make_permit(admin_client, applicant_client, owner_name="Pat Pretender")
    with pool.connection() as conn:
        parcel = find_or_create_parcel_for_permit(conn, permit, allow_create=True)
    assert sql("SELECT owner_name FROM permit_parcels WHERE id = %s", parcel) == ("",)


@pytest.mark.parametrize(("day", "result", "text"), [
    ("May 1, 2027", "passed", "May 1, 2027 (Passed)"),
    ("", "pending", "Not yet inspected"),
    ("", "passed", "Passed (date not recorded)"),
])
def test_the_last_inspection_of_a_compliance_program(day, result, text):
    assert last_inspection_text(day, result) == text


@pytest.mark.parametrize(("status", "given"), [("under_review", 400), ("approved", 400), ("issued", 200), ("closed", 200)])
def test_only_a_permit_that_was_issued_has_a_certificate(admin_client, applicant_client, status, given):
    permit = permit_with_status(admin_client, applicant_client, status)
    sql("INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, result) VALUES (%s, 'Final', '2026-01-05', 'passed') RETURNING id", permit["id"])
    res = admin_client.get(f"/api/permits/{permit['id']}/certificate-of-occupancy")
    assert res.status_code == given, res.text
    assert given == 200 or "only available after a permit is Issued" in res.json()["detail"]
