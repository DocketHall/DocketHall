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


import pytest

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree


@pytest.mark.parametrize(("path", "field", "limit"), [
    ("/api/permits/public/lookup", "q", 200),
    ("/api/records/public", "q", 200),
    ("/api/records/requests", "q", 200),
    ("/api/records/requests/public-lookup", "request_number", 64),
    ("/api/blog/public", "q", 200),
    ("/api/blog/public", "category", 64),
    ("/api/codification/public", "q", 200),
    ("/api/complaints/public-log", "q", 200),
    ("/api/complaints/public-lookup", "number", 64),
    ("/api/complaints/work-orders/public-lookup", "work_order_number", 64),
])
def test_searches_refuse_very_long_text(admin_client, path, field, limit):
    assert admin_client.get(path, params={field: "x" * limit}).status_code in (200, 404)
    assert admin_client.get(path, params={field: "x" * (limit + 1)}).status_code == 422


def test_complaint_lookup_needs_three_characters(anon_client):
    assert anon_client.get("/api/complaints/public-lookup?number=ab").status_code == 422


@pytest.mark.parametrize("field", ["fee_schedule_url", "payment_url"])
@pytest.mark.parametrize("url", [
    "https://example.com/%5cother", "https://example.com/%5Cother", "https://example.com\\other",
    "https://example.com/a\nb", "https://example.com/\x7f", "javascript:alert(1)", "//example.com/a",
])
def test_portal_links_must_be_plain_web_addresses(admin_client, field, url):
    assert admin_client.put("/api/permits/admin/settings", json={field: url}).status_code == 400
    ok(admin_client.put("/api/permits/admin/settings", json={field: "https://example.com/fees"}))


@pytest.mark.parametrize("number", ["../../etc", "A B", "<b>1</b>", "x" * 65, "-1"])
def test_imported_permit_numbers_must_be_plain(admin_client, number):
    good = f"HIST-{uid()}"
    text = f"permit_number,applicant_name\n{number},Alex\n{good},Alex\n"
    done = ok(agree(admin_client, "POST", "/api/permits/import-csv", files={"file": ("old.csv", text, "text/csv")}))
    assert (done["imported"], done["skipped"]) == (1, 1) and "invalid permit_number" in done["errors"][0]
    assert sql("SELECT count(*) FROM permits WHERE permit_number = %s", good) == (1,)


@pytest.mark.parametrize(("status", "steps"), [
    ("submitted", ["in_progress"]), ("under_review", ["in_progress"]), ("needs_info", ["revisions_required"]), ("closed", []),
])
def test_an_imported_permit_under_review_has_its_review_steps(admin_client, status, steps):
    number = f"HIST-{uid()}"
    text = f"permit_number,applicant_name,status\n{number},Alex,{status}\n"
    ok(agree(admin_client, "POST", "/api/permits/import-csv", files={"file": ("old.csv", text, "text/csv")}))
    made = sql("SELECT array_agg(w.status) FROM permit_workflow_steps w JOIN permits p ON p.id = w.permit_id WHERE permit_number = %s", number)
    assert (made[0] or []) == steps
