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

"""Reading permits and parcels, their exports, and a document whose file is gone."""

from __future__ import annotations

import uuid
from tests.support.questions import agree



def test_missing_s3_permit_document_returns_404_not_500(admin_client):
    cat = admin_client.get("/api/permits/public/catalog").json()
    types = cat.get("types") or []
    uses = cat.get("uses") or []
    if not types or not uses:
        return
    ptype_id = types[0]["id"]
    matching_uses = [u for u in uses if u.get("permit_type_id") in (None, ptype_id)] or uses
    p_res = admin_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": matching_uses[0]["id"],
            "applicant_name": "Missing File",
            "applicant_email": "mf@example.com",
            "property_address": "100 Main St",
            "description": "Missing file 404 test",
            "accepted_terms": True,
        },
    )
    assert p_res.status_code == 201
    pid = p_res.json()["id"]
    from app.db import pool
    with pool.connection() as conn:
        did = conn.execute(
            "INSERT INTO permit_documents (permit_id, filename, object_key) VALUES (%s, 'missing.pdf', 'permits/missing/nope.pdf') RETURNING id",
            (pid,),
        ).fetchone()[0]
    try:
        dl = admin_client.get(f"/api/permits/{pid}/documents/{did}/download")
        assert dl.status_code == 404
    finally:
        agree(admin_client, "DELETE", f"/api/permits/{pid}")


def test_permits_public_and_admin_reads_and_exports(anon_client, applicant_client, admin_client):
    assert anon_client.get("/api/permits/public/catalog").status_code == 200
    assert anon_client.get("/api/permits/parcels").status_code in (401, 403)
    assert applicant_client.get("/api/permits/reports/summary").status_code == 403

    for path in (
        "/api/permits",
        "/api/permits/parcels",
        "/api/permits/parcels/map",
        "/api/permits/contractors",
        "/api/permits/compliance-programs",
        "/api/permits/inspections/queue",
        "/api/permits/reports/summary",
        "/api/permits/link-candidates",
    ):
        res = admin_client.get(path)
        assert res.status_code == 200, f"{path} failed: {res.status_code} {res.text}"

    csv_res = admin_client.get("/api/permits/export.csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers.get("content-type", "")

    rep_csv = admin_client.get("/api/permits/reports/summary.csv")
    assert rep_csv.status_code == 200
    assert "text/csv" in rep_csv.headers.get("content-type", "")


def test_parcel_crud_and_property_profile(admin_client):
    pid = f"P-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/permits/parcels",
        json={"parcel_id": pid, "address": "100 Civic Way", "owner_name": "City Test"},
    )
    assert created.status_code == 201, created.text
    parcel_pk = created.json()["id"]

    profile = admin_client.get(f"/api/permits/parcels/profile?parcel_id={pid}")
    assert profile.status_code == 200
    assert profile.json().get("parcel", {}).get("parcel_id") == pid

    assert agree(admin_client, "DELETE", f"/api/permits/parcels/{parcel_pk}").status_code in (200, 204)


def test_parcels_map_reports_null_open_code_cases_when_counting_fails(admin_client, monkeypatch):
    from types import SimpleNamespace
    from app.modules.permits.parcels import views as parcel_views

    pid = f"P-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/permits/parcels",
        json={"parcel_id": pid, "address": "200 Civic Way", "owner_name": "City Test"},
    )
    assert created.status_code == 201, created.text
    parcel_pk = created.json()["id"]

    def fail_open_by_address(_conn):
        raise RuntimeError("complaints table unavailable")

    monkeypatch.setattr(parcel_views, "find_offer", lambda _proto: SimpleNamespace(open_by_address=fail_open_by_address))
    try:
        res = admin_client.get("/api/permits/parcels/map")
        assert res.status_code == 200, res.text
        match = [p for p in res.json() if p["parcel_id"] == pid]
        assert len(match) == 1
        assert match[0]["open_code_cases"] is None
    finally:
        agree(admin_client, "DELETE", f"/api/permits/parcels/{parcel_pk}")
