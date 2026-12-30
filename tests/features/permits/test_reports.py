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

"""Reports."""

from __future__ import annotations

import pytest

import csv
import io

from app.db import pool
from tests.support.questions import agree


def _issued_permit(client, address: str, fee: str, value: str = "1000.00") -> int:
    catalog = client.get("/api/permits/public/catalog").json()
    # A type with a set price writes its own fee entry, which would replace the fee set below. Other tests
    # add such types to the shared catalog, so the first use is not always a quoted one.
    quoted = {t["id"] for t in catalog["types"] if t.get("pricing_mode") in (None, "", "quote_required")}
    use = next(u for u in catalog["uses"] if u["permit_type_id"] in quoted)
    res = client.post(
        "/api/permits",
        json={
            "permit_type_id": use["permit_type_id"],
            "permit_use_id": use["id"],
            "applicant_name": "Report Tester",
            "applicant_email": "report@example.com",
            "property_address": address,
            "description": "Deck",
            "estimated_value": value,
            "accepted_terms": True,
        },
    )
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    upd = client.patch(f"/api/permits/{pid}", json={"status": "issued", "fee_amount": fee})
    assert upd.status_code == 200, upd.text
    return pid

def _set_times(pid: int, stamp: str) -> None:
    with pool.connection() as conn:
        conn.execute("UPDATE permits SET created_at = %s, issued_at = %s WHERE id = %s", (stamp, stamp, pid))

def _row(client, year: int, address: str) -> dict:
    rows = client.get(f"/api/permits/reports/doli?year={year}").json()["rows"]
    return next(r for r in rows if r["project_address"] == address)


@pytest.mark.usefixtures("sample_city")
def test_totals_row_lines_up_with_headers(admin_client):
    pid = _issued_permit(admin_client, "1 Totals Way", "100.00")
    _set_times(pid, "2031-06-15 12:00:00+00")
    for show_license in (False, True):
        cfg = {"include_contractor_license": show_license}
        assert admin_client.put("/api/permits/reports/doli/config", json=cfg).status_code == 200
        text = admin_client.get("/api/permits/reports/doli.csv?year=2031").text.lstrip("\ufeff")
        rows = list(csv.reader(io.StringIO(text)))
        headers = rows[1]
        totals = next(r for r in rows if r and r[0] == "Totals")
        assert len(totals) == len(headers)
        assert totals[headers.index("Valuation")] == "1000.00"
        assert totals[headers.index("City Fee")] == "100.00"


@pytest.mark.usefixtures("sample_city")
def test_paid_mark_needs_a_zero_balance(admin_client):
    address = "2 Partial Way"
    pid = _issued_permit(admin_client, address, "500.00")
    _set_times(pid, "2032-06-15 12:00:00+00")

    def pay(cents: int) -> None:
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, status) "
                "VALUES (%s, 'payment', 'base_permit', 'Payment', %s, 'paid')",
                (pid, cents),
            )

    pay(1000)
    assert _row(admin_client, 2032, address)["paid_mark"] == ""
    pay(49000)
    assert _row(admin_client, 2032, address)["paid_mark"] == "x"


@pytest.mark.usefixtures("sample_city")
def test_zero_surcharge_rate_adds_no_minimum(admin_client):
    address = "3 Surcharge Way"
    pid = _issued_permit(admin_client, address, "100.00")
    _set_times(pid, "2033-06-15 12:00:00+00")
    cfg = {"surcharge_rate": 0, "min_surcharge": 1.0}
    assert admin_client.put("/api/permits/reports/doli/config", json=cfg).status_code == 200
    assert _row(admin_client, 2033, address)["surcharge"] == 0.0
    assert admin_client.put("/api/permits/reports/doli/config", json={}).status_code == 200


def test_assessor_title_without_dates(admin_client):
    text = admin_client.get("/api/permits/reports/assessor.csv").text
    assert "Permit Log for All Dates" in text.splitlines()[0]


@pytest.mark.usefixtures("sample_city")
def test_evening_filing_keeps_the_city_date(admin_client):
    address = "4 Midnight Way"
    pid = _issued_permit(admin_client, address, "100.00")
    # 7pm on 31 December 2034 in the default America/Chicago zone.
    _set_times(pid, "2035-01-01 01:00:00+00")
    assert _row(admin_client, 2034, address)["date_issued"] == "2034-12-31"
    res = admin_client.get("/api/permits/reports/assessor?date_field=filed&start_date=2034-12-31&end_date=2034-12-31")
    row = next(r for r in res.json()["rows"] if r["owner_address"] == address)
    assert row["file_date"] == row["permit_date"] == "2034-12-31"


@pytest.mark.usefixtures("sample_city")
def test_assessment_final_date_is_saved_and_reported(admin_client):
    address = "5 Assessment Way"
    pid = _issued_permit(admin_client, address, "100.00")

    def reported() -> str:
        rows = admin_client.get("/api/permits/reports/assessor").json()["rows"]
        return next(r for r in rows if r["owner_address"] == address)["assessment_final_date"]

    # Issuing sets an expiration date, which must not stand in for the assessment date.
    assert reported() == ""
    res = agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"assessment_final_date": "2031-03-15"})
    assert res.status_code == 200, res.text
    assert res.json()["assessment_final_date"] == "2031-03-15"
    assert reported() == "2031-03-15"
    # An unrelated edit keeps it.
    assert admin_client.patch(f"/api/permits/{pid}", json={"review_notes": "ok"}).status_code == 200
    assert reported() == "2031-03-15"
    bad = admin_client.patch(f"/api/permits/{pid}", json={"assessment_final_date": "soon"})
    assert bad.status_code == 400
    assert admin_client.patch(f"/api/permits/{pid}", json={"assessment_final_date": ""}).status_code == 200
    assert reported() == ""
