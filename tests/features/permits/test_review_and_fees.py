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

"""Review and fees."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import date, timedelta

import pytest


def _catalog(admin, *, fee="", **type_fields):
    tag = uuid.uuid4().hex[:8]
    t = admin.post("/api/permits/admin/types", json={"name": f"Type {tag}", "sort_order": 1000, **type_fields})
    assert t.status_code == 201, t.text
    u = admin.post("/api/permits/admin/uses", json={"permit_type_id": t.json()["id"], "name": f"Use {tag}", "fee_amount": fee, "sort_order": 1000})
    assert u.status_code == 201, u.text
    return {"permit_type_id": t.json()["id"], "permit_use_id": u.json()["id"]}

def _permit(admin, client=None, *, fee="", catalog=None, **fields):
    body = {
        **(catalog or _catalog(admin, fee=fee)),
        "applicant_name": "Alex Applicant",
        "applicant_email": "alex@example.com",
        "property_address": f"{uuid.uuid4().int % 90000 + 10000} Test St",
        "accepted_terms": True,
        **fields,
    }
    res = (client or admin).post("/api/permits", json=body)
    assert res.status_code == 201, res.text
    return res.json()

def _ok(res, status=200):
    assert res.status_code == status, res.text
    return res.json()

@pytest.fixture()
def db(api_client):
    from app.db import pool

    def run(query, params=()):
        with pool.connection() as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else None

    return run

def _contractor(admin, **fields):
    res = admin.post(
        "/api/permits/contractors",
        json={"license_number": f"T-{uuid.uuid4().hex[:8]}", "business_name": "Test Builders", **fields},
    )
    assert res.status_code == 201, res.text
    return res.json()

YESTERDAY = (date.today() - timedelta(days=2)).isoformat()

NEXT_YEAR = (date.today() + timedelta(days=365)).isoformat()

@pytest.fixture()
def sent(monkeypatch):
    """Capture applicant emails instead of sending them."""
    mails = []

    def capture(to_emails, subject, body, **kwargs):
        mails.append({"to": to_emails, "subject": subject, "body": body, **kwargs})

    for mod in ("routes", "notices", "status_changes", "workflow_and_inspections", "fees_and_renewals"):
        monkeypatch.setattr(f"app.permits.{mod}.send_direct_email", capture)
    return mails

# ------------------------------------------------------------------ inspections
def _inspect(admin, permit_id, **patch):
    out = _ok(admin.post(f"/api/permits/{permit_id}/inspections", json={"inspection_type": "Final Inspection"}), 201)
    insp = out["inspections"][-1]
    return insp, admin.patch(f"/api/permits/{permit_id}/inspections/{insp['id']}", json=patch) if patch else None

# ------------------------------------------------------------------ parcels
def _parcel(admin, **fields):
    body = {"parcel_id": f"P-{uuid.uuid4().hex[:8]}", **fields}
    return body["parcel_id"], _ok(admin.post("/api/permits/parcels", json=body), 201)

# ------------------------------------------------------------------ reports
def _export(admin, status):
    res = admin.get(f"/api/permits/export.csv?status={status}")
    assert res.status_code == 200, res.text
    return {row["Permit Number"] for row in csv.DictReader(io.StringIO(res.text))}


# ------------------------------------------------------------------ fees
@pytest.mark.parametrize("entry_type", ["payment", "waiver", "escrow_deposit"])
def test_first_ledger_entry_keeps_the_quoted_fee(admin_client, entry_type):
    p = _permit(admin_client, fee="$50.00")
    out = _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": entry_type, "description": "Entry", "amount_dollars": 20}), 201)
    assert out["fee_amount"] == "$50.00"
    assert out["fee_summary"]["balance_due_cents"] == (5000 if entry_type == "escrow_deposit" else 3000)
    assert out["payment_status"] == "unpaid"


def test_paying_the_quoted_fee_in_full_marks_the_permit_paid(admin_client):
    p = _permit(admin_client, fee="$50.00")
    out = _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": "payment", "description": "Check", "amount_dollars": 50}), 201)
    assert (out["fee_amount"], out["payment_status"], out["fee_summary"]["balance_due_cents"]) == ("$50.00", "paid", 0)


def test_quoted_fee_already_marked_paid_stays_paid_after_an_escrow_entry(admin_client):
    p = _permit(admin_client, fee="$50.00")
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"payment_status": "paid"}))
    out = _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": "escrow_deposit", "description": "Escrow", "amount_dollars": 500}), 201)
    assert (out["payment_status"], out["fee_summary"]["payments_cents"], out["fee_summary"]["balance_due_cents"]) == ("paid", 5000, 0)


def test_permit_with_unpaid_quoted_fee_cannot_be_closed_without_override(admin_client):
    p = _permit(admin_client, fee="$50.00")
    assert p["fee_summary"]["balance_due_cents"] == 5000
    res = admin_client.patch(f"/api/permits/{p['id']}", json={"status": "closed"})
    assert res.status_code == 400 and "$50.00" in res.json()["detail"]
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "closed", "override_unpaid_balance": True}))


def test_counter_payment_is_stored_as_paid_and_cannot_be_deleted(admin_client, db):
    p = _permit(admin_client, fee="$50.00")
    for status in ({}, {"status": "unpaid"}):
        out = _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": "payment", "description": "Cash", "amount_dollars": 10, **status}), 201)
        entry = out["fee_entries"][-1]
        assert entry["status"] == "paid" and entry["paid_at"]
        assert admin_client.delete(f"/api/permits/{p['id']}/fees/{entry['id']}").status_code == 409

    # Payments stored before this rule are protected too, and corrected at startup.
    db("UPDATE permit_fee_entries SET status = 'unpaid', paid_at = NULL WHERE id = %s", (entry["id"],))
    assert admin_client.delete(f"/api/permits/{p['id']}/fees/{entry['id']}").status_code == 409
    from app.permits import bootstrap

    bootstrap()
    assert db("SELECT status, paid_at IS NOT NULL FROM permit_fee_entries WHERE id = %s", (entry["id"],)) == [("paid", True)]


def test_refund_corrects_a_payment_and_cannot_exceed_it(admin_client):
    p = _permit(admin_client, fee="$50.00")
    url = f"/api/permits/{p['id']}/fees"
    _ok(admin_client.post(url, json={"entry_type": "payment", "description": "Typo", "amount_dollars": 50}), 201)
    assert admin_client.post(url, json={"entry_type": "refund", "description": "Too much", "amount_dollars": 51}).status_code == 400
    out = _ok(admin_client.post(url, json={"entry_type": "refund", "description": "Correction", "amount_dollars": 45}), 201)
    assert (out["fee_summary"]["balance_due_cents"], out["payment_status"]) == (4500, "unpaid")


def test_external_payment_link_asks_for_the_remaining_balance():
    from app.permits import build_external_payment_url

    base = "https://secure.cpteller.com/terminal/portal/?op=X"
    summary = {"fees_assessed_cents": 12000, "balance_due_cents": 2050}
    assert "Amount=20.50" in build_external_payment_url(base, {"fee_amount": "$120.00", "fee_summary": summary})
    assert "Amount=120.00" in build_external_payment_url(base, {"fee_amount": "$120.00"})


# ------------------------------------------------------------------ status rules
def test_issued_permit_can_be_edited_after_the_contractor_lapses(admin_client):
    ctr = _contractor(admin_client, insurance_expires_at=NEXT_YEAR)
    p = _permit(admin_client, contractor_id=ctr["id"])
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "issued"}))
    _ok(admin_client.patch(f"/api/permits/contractors/{ctr['id']}", json={"insurance_expires_at": YESTERDAY}))
    out = _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"project_description": "Updated"}))
    assert out["project_description"] == "Updated"
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "issued", "review_notes": "same status"}))

    # Issuing is still blocked.
    p2 = _permit(admin_client, contractor_id=ctr["id"])
    assert admin_client.patch(f"/api/permits/{p2['id']}", json={"status": "issued"}).status_code == 400
    assert admin_client.get(f"/api/permits/{p2['id']}").json()["status"] == "submitted"


def test_shared_status_change_applies_gates_dates_and_log(admin_client, db):
    from app.db import pool
    from app.permits.status_changes import apply_permit_status_change
    from fastapi import HTTPException

    user = {"username": "admin"}
    prereq = _permit(admin_client)
    cat = _catalog(admin_client, expiration_rule="one_year")
    p = _permit(admin_client, catalog=cat, prerequisite_permit_id=prereq["id"])
    with pool.connection() as conn, pytest.raises(HTTPException) as exc, conn.transaction():
        apply_permit_status_change(conn, p["id"], "issued", user)
    assert exc.value.status_code == 400 and prereq["permit_number"] in exc.value.detail

    with pool.connection() as conn, conn.transaction():
        change = apply_permit_status_change(conn, p["id"], "issued", user, override_gates=True, review_notes="Approved by phone")
    assert change["changed"] and change["previous_status"] == "submitted"
    out = admin_client.get(f"/api/permits/{p['id']}").json()
    assert out["status"] == "issued" and out["issued_at"] and out["expires_at"] and out["review_notes"] == "Approved by phone"
    assert any(e["action"] == "Status -> issued" for e in out["activity_log"])

    with pool.connection() as conn, pytest.raises(HTTPException):
        apply_permit_status_change(conn, p["id"], "bogus", user)


def test_status_change_emails_the_applicant_once(admin_client, sent):
    p = _permit(admin_client)
    sent.clear()
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "under_review"}))
    assert [m["subject"] for m in sent if "Status Updated" in m["subject"]] == [f"[DocketHall] Permit {p['permit_number']} Status Updated: Under Review"]


@pytest.mark.parametrize("blocker", ["contractor", "prerequisite", None])
def test_auto_issue_on_payment_respects_issuance_checks(admin_client, blocker):
    cat = _catalog(admin_client, pricing_mode="fixed_instant", base_fee_cents=2500, auto_issue_on_payment=True)
    extra = {}
    if blocker == "contractor":
        extra["contractor_id"] = _contractor(admin_client, insurance_expires_at=YESTERDAY)["id"]
    elif blocker == "prerequisite":
        extra["prerequisite_permit_id"] = _permit(admin_client)["id"]
    p = _permit(admin_client, catalog=cat, **extra)
    out = _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": "payment", "description": "Check", "amount_dollars": 25}), 201)
    assert out["payment_status"] == "paid"
    assert out["status"] == ("submitted" if blocker else "issued")
    assert any(e["action"] == "Auto-Issue Held" for e in out["activity_log"]) is bool(blocker)


def test_applicant_sees_review_notes_but_not_internal_fields(admin_client, applicant_client):
    p = _permit(admin_client, applicant_client)
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "needs_info", "review_notes": "Please add a site plan."}))
    seen = applicant_client.get(f"/api/permits/{p['id']}").json()
    assert seen["review_notes"] == "Please add a site plan."
    assert seen["activity_log"] == [] and seen["reviewed_by"] == ""


# ------------------------------------------------------------------ drafts and contractor links
def test_draft_can_drop_its_contractor(admin_client, applicant_client):
    ctr = _contractor(admin_client)
    d = _permit(admin_client, applicant_client, contractor_id=ctr["id"], save_as_draft=True)
    assert d["contractor_id"] == ctr["id"]
    kept = _ok(applicant_client.patch(f"/api/permits/{d['id']}/draft", json={"project_name": "Deck"}))
    assert kept["contractor_id"] == ctr["id"]
    out = _ok(applicant_client.patch(f"/api/permits/{d['id']}/draft", json={"contractor_id": None, "contractor_name": "", "contractor_license": ""}))
    assert (out["contractor_id"], out["contractor_name"], out["contractor_license"]) == (None, "", "")


def test_changing_only_the_license_relinks_the_contractor(admin_client):
    a, b = _contractor(admin_client), _contractor(admin_client, business_name="Other Builders")
    p = _permit(admin_client, contractor_id=a["id"])
    out = _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"contractor_license": b["license_number"]}))
    assert out["contractor_id"] == b["id"]
    out = _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"contractor_id": a["id"]}))
    assert (out["contractor_id"], out["contractor_license"]) == (a["id"], a["license_number"])


def test_drawn_signature_is_accepted_and_other_data_is_refused(admin_client):
    p = _permit(admin_client)
    signature = "data:image/png;base64,iVBORw0KGgo" + "A" * 8000
    _, res = _inspect(admin_client, p["id"], result="passed", signature_data=signature)
    assert _ok(res)["inspections"][-1]["signature_data"] == signature
    for bad in ("data:text/html;base64,PHA+", "data:image/svg+xml;base64,PHN2Zz4=", "data:image/png;base64,iVBORw0KGgo" + "A" * 200_000):
        assert _inspect(admin_client, p["id"], signature_data=bad)[1].status_code == 422


def test_applicant_is_emailed_about_results_not_checklist_ticks(admin_client, sent):
    p = _permit(admin_client)
    insp, _ = _inspect(admin_client, p["id"])
    url = f"/api/permits/{p['id']}/inspections/{insp['id']}"
    sent.clear()
    _ok(admin_client.patch(url, json={"checklist": [{**insp["checklist"][0], "status": "pass"}]}))
    _ok(admin_client.patch(url, json={"notes": "Looks good", "result": "scheduled"}))
    assert not [m for m in sent if m["to"] == ["alex@example.com"]]
    _ok(admin_client.patch(url, json={"scheduled_date": NEXT_YEAR}))
    _ok(admin_client.patch(url, json={"result": "passed"}))
    mails = [m for m in sent if m["to"] == ["alex@example.com"]]
    assert len(mails) == 2 and NEXT_YEAR in mails[0]["body"] and "passed" in mails[1]["body"]


def test_certificate_of_occupancy_needs_a_passed_inspection(admin_client, applicant_client):
    p = _permit(admin_client, applicant_client)
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "issued"}))
    url = f"/api/permits/{p['id']}/certificate-of-occupancy"
    assert admin_client.get(url).status_code == 400
    assert applicant_client.get(f"{url}?force=true").status_code == 400
    assert admin_client.get(f"{url}?force=true").status_code == 200
    _inspect(admin_client, p["id"], result="passed")
    assert applicant_client.get(url).status_code == 200


def test_saving_an_existing_parcel_changes_only_the_sent_fields(admin_client):
    pid, _ = _parcel(admin_client, address="1 Elm St", owner_name="Old", zoning_district="R-1", notes="Keep", latitude=45.0, longitude=-93.0)
    profile = admin_client.get(f"/api/permits/parcels/profile?parcel_id={pid}").json()["parcel"]
    assert (profile["zoning_district"], profile["latitude"], profile["longitude"]) == ("R-1", 45.0, -93.0)

    out = _ok(admin_client.post("/api/permits/parcels", json={"parcel_id": pid, "owner_name": "New"}), 201)
    assert (out["owner_name"], out["zoning_district"], out["address"], out["notes"], out["latitude"]) == ("New", "R-1", "1 Elm St", "Keep", 45.0)
    out = _ok(admin_client.post("/api/permits/parcels", json={"parcel_id": pid, "notes": ""}), 201)
    assert (out["notes"], out["owner_name"]) == ("", "New")
    assert _ok(admin_client.post("/api/permits/parcels", json={"parcel_id": pid}), 201)["owner_name"] == "New"


def test_property_profile_excludes_similar_addresses(admin_client):
    n = str(uuid.uuid4().int % 90000 + 10000)
    here = _permit(admin_client, property_address=f"{n} Cedar Lane")
    unit = _permit(admin_client, property_address=f"{n} cedar lane, Unit 2")
    _permit(admin_client, property_address=f"3{n} Cedar Lane")
    _permit(admin_client, property_address=f"{n} Cedar Lane North")
    rows = admin_client.get("/api/permits/parcels/profile", params={"address": f"{n} Cedar Lane"}).json()["permits"]
    assert {r["id"] for r in rows} == {here["id"], unit["id"]}
    assert admin_client.get("/api/permits/parcels/profile", params={"address": "5 (rear) Main+St."}).status_code == 200


def test_parcel_with_surveys_needs_an_explicit_choice(admin_client, db, monkeypatch):
    _, parcel = _parcel(admin_client, address="9 Survey Rd")
    up = admin_client.post(
        f"/api/permits/parcels/{parcel['id']}/surveys",
        data={"survey_type": "boundary"},
        files={"file": ("survey.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    key = db("SELECT object_key FROM property_surveys WHERE property_id = %s", (parcel["id"],))[0][0]
    res = admin_client.delete(f"/api/permits/parcels/{parcel['id']}")
    assert res.status_code == 409 and "1 survey" in res.json()["detail"]
    assert db("SELECT COUNT(*) FROM property_surveys WHERE property_id = %s", (parcel["id"],)) == [(1,)]

    removed = []
    monkeypatch.setattr("app.permits.imports_and_contractors._remove_storage_objects", removed.extend)
    _ok(admin_client.delete(f"/api/permits/parcels/{parcel['id']}?delete_surveys=true"))
    assert removed == [key]


# ------------------------------------------------------------------ renewals and sample data
def test_renewals_bill_only_recent_annual_licenses(admin_client, db, sent):
    soon = date.today() + timedelta(days=10)
    construction = _permit(admin_client)
    annual_cat = _catalog(admin_client, kind="annual_license")
    due, stale, renewed = (_permit(admin_client, catalog=annual_cat) for _ in range(3))
    for p, exp in ((construction, soon), (due, soon), (stale, date.today() - timedelta(days=400)), (renewed, soon)):
        db("UPDATE permits SET status = 'issued', expires_at = %s WHERE id = %s", (exp, p["id"]))
    db("UPDATE permits SET renewed_from_id = %s WHERE id = %s", (renewed["id"], _permit(admin_client)["id"]))

    items = admin_client.get("/api/permits/renewals/upcoming?days=30").json()["items"]
    ids = {i["source_id"] for i in items if i["category"] == "business_license"}
    assert due["id"] in ids
    assert not ids & {construction["id"], stale["id"], renewed["id"]}

    sent.clear()
    _ok(admin_client.post("/api/permits/renewals/generate", json={"days_ahead": 30}))
    mail = next(m for m in sent if due["permit_number"] in m["subject"])
    assert "sign in to My Account" in mail["body"] and mail["link_path"] == "/app/my-account"


@pytest.mark.parametrize("demo", ["", "1"])
def test_sample_records_are_seeded_only_in_demo_mode(api_client, monkeypatch, demo):
    from contextlib import contextmanager

    from app.db import pool
    from app.permits import schema

    class Conn:
        """Records inserts while the seeded tables look empty."""

        def __init__(self, conn):
            self.conn, self.inserted = conn, []

        def execute(self, query, params=()):
            text = str(query)
            for table in ("contractor_licenses", "recurring_compliance_programs"):
                if text.startswith(f"SELECT COUNT(*) FROM {table}"):
                    return self.conn.execute("SELECT 0")
                if text.startswith(f"INSERT INTO {table}"):
                    self.inserted.append(table)
                    return None
            if "Small Craft Permits" in text and text.startswith("INSERT INTO permit_types"):
                self.inserted.append("small_craft")
            return self.conn.execute(query, params)

    monkeypatch.setenv("DEMO_MODE", demo)
    with pool.connection() as real:
        conn = Conn(real)

        class Pool:
            @contextmanager
            def connection(self):
                yield conn

        monkeypatch.setattr(schema, "pool", Pool())
        schema.bootstrap()
    samples = {"contractor_licenses", "recurring_compliance_programs", "small_craft"}
    assert set(conn.inserted) == (samples if demo else set())


def test_export_honours_every_review_filter(admin_client, db):
    plain = _permit(admin_client)
    db("DELETE FROM permit_workflow_steps WHERE permit_id = %s", (plain["id"],))
    annual = _permit(admin_client, catalog=_catalog(admin_client, kind="annual_license"))
    expiring = _permit(admin_client)
    db("UPDATE permits SET expires_at = CURRENT_DATE + 5 WHERE id = %s", (expiring["id"],))
    clock = _permit(admin_client)
    db("UPDATE permits SET planning_data = %s::jsonb WHERE id = %s", (json.dumps({"complete_date": "2026-01-05"}), clock["id"]))
    mine = _permit(admin_client)
    db("UPDATE permit_workflow_steps SET assigned_to = 'admin' WHERE permit_id = %s AND status = 'in_progress'", (mine["id"],))

    for status, expected in (
        ("annual_license", annual), ("expiring", expiring), ("statutory_clock", clock),
        ("waiting_on_me", mine), ("outstanding_review", mine), ("submitted", plain),
    ):
        numbers = _export(admin_client, status)
        assert expected["permit_number"] in numbers, status
        if status != "submitted":
            assert plain["permit_number"] not in numbers, status


def test_waived_fee_is_not_outstanding_in_the_summary(admin_client):
    before = admin_client.get("/api/permits/reports/summary").json()["revenue"]
    p = _permit(admin_client)
    out = _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": "fee", "description": "Review", "amount_dollars": 40}), 201)
    _ok(admin_client.patch(f"/api/permits/{p['id']}/fees/{out['fee_entries'][0]['id']}", json={"status": "waived"}))
    after = admin_client.get("/api/permits/reports/summary").json()["revenue"]
    assert after["balance_due_cents"] == before["balance_due_cents"]
    assert after["waivers_cents"] == before["waivers_cents"] + 4000


def test_state_surcharge_column_follows_the_category(admin_client):
    p = _permit(admin_client)
    for category, desc, amount in (
        ("state_surcharge", "State fee", 5), ("admin", "Late filing surcharge", 7), ("base_permit", "Building plan review permit", 11),
    ):
        _ok(admin_client.post(f"/api/permits/{p['id']}/fees", json={"entry_type": "fee", "category": category, "description": desc, "amount_dollars": amount}), 201)
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "issued"}))
    rows = admin_client.get("/api/permits/reports/doli").json()["rows"]
    row = next(r for r in rows if r["permit_number"] == p["permit_number"])
    assert (row["surcharge"], row["city_fee"], row["plan_check_fee"]) == (5.0, 18.0, 0.0)


def test_fee_quoted_after_an_escrow_deposit_survives_a_payment(admin_client, db):
    permit = _permit(admin_client)
    url = f"/api/permits/{permit['id']}/fees"
    _ok(admin_client.post(url, json={"entry_type": "escrow_deposit", "description": "Bond", "amount_dollars": 500}), 201)
    db("UPDATE permits SET fee_amount = '$100.00' WHERE id = %s", (permit["id"],))
    updated = _ok(admin_client.post(url, json={"entry_type": "payment", "description": "Check", "amount_dollars": 40}), 201)
    assert updated["fee_amount"] == "$100.00"
    assert updated["fee_summary"]["balance_due_cents"] == 6000
