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

"""A list of permits has one line of each. It says the same as the permit itself, and nothing that hangs off it."""

import pytest

from tests.support.payments import make_permit, ok, sql, uid


@pytest.fixture
def permit(admin_client, applicant_client):
    made = make_permit(admin_client, applicant_client, property_address=f"{uid()} List Ln")
    url = f"/api/permits/{made['id']}"
    ok(admin_client.post(f"{url}/workflow", json={"step_name": "Zoning", "department": "Planning", "status": "in_progress", "notes": "For staff only"}), 201)
    return made


@pytest.mark.parametrize("who, address", [("admin_client", "/api/permits"), ("applicant_client", "/api/permits/mine")])
def test_a_line_says_the_same_as_the_permit(who, address, permit, request):
    client = request.getfixturevalue(who)
    [line] = [row for row in ok(client.get(address)) if row["id"] == permit["id"]]
    record = ok(client.get(f"/api/permits/{permit['id']}"))
    assert line == {name: record[name] for name in line}
    assert line["fee_summary"]["balance_due_cents"] == 10000
    assert [step["step_name"] for step in line["workflow_steps"]][-1:] == ["Zoning"]
    assert not {"messages", "activity_log", "fee_entries", "inspections", "documents", "custom_data", "review_notes"} & set(line)


def test_a_line_keeps_staff_notes_from_the_applicant(applicant_client, permit):
    assert "For staff only" not in applicant_client.get("/api/permits/mine").text


def test_a_line_names_the_documents_that_are_missing(admin_client, permit):
    sql("UPDATE permit_uses SET requires_plans = TRUE WHERE id = %s", permit["permit_use_id"])
    try:
        [line] = [row for row in ok(admin_client.get("/api/permits")) if row["id"] == permit["id"]]
        assert "Design Plans" in line["missing_documents"]
    finally:
        sql("UPDATE permit_uses SET requires_plans = FALSE WHERE id = %s", permit["permit_use_id"])
