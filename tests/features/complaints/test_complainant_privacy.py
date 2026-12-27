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


"""Staff who handle complaints without the right to see who complained never learn it, whatever they do with the case."""

from datetime import date, timedelta

import pytest

from tests.support.complaints import attach, file_complaint, say, staff
from tests.support.payments import ok
from tests.support.questions import agree

SOON = (date.today() + timedelta(days=10)).isoformat()
WHO = {"complainant_name": "Robin Vale", "complainant_email": "robin@example.com", "complainant_phone": "555-0142",
       "complainant_address": "9 Elm St"}


@pytest.fixture()
def case(applicant_client):
    """Filed by a resident who also wrote a message and added a file they asked to keep confidential."""
    made = file_complaint(applicant_client, **WHO, subject_property_address="40 Oak Ave", ordinance_section="Sec. 4-2")
    ok(say(applicant_client, made), 201)
    ok(attach(applicant_client, made, name="confidential.txt", is_confidential="true"))
    return {**made, "username": ok(applicant_client.get("/api/me"))["username"]}


ACTIONS = {
    "open": lambda c, case, url: c.get(url),
    "list": lambda c, case, url: c.get("/api/complaints"),
    "change": lambda c, case, url: c.patch(url, json={"internal_notes": "Called"}),
    "message": lambda c, case, url: say(c, case),
    "add a file": lambda c, case, url: attach(c, case, is_confidential="false"),
    "notice of violation": lambda c, case, url: agree(c, "POST",
        f"{url}/nov", json={"issuing_official": "Clerk", "required_action": "Mow", "observed_violation": "Grass over 12 inches", "compliance_deadline": SOON, "violation_datetime": "2026-01-05"}),
    "reinspection": lambda c, case, url: c.post(f"{url}/reinspections", json={"outcome": "scheduled", "inspect_date": SOON}),
    "delete a reinspection": lambda c, case, url: c.delete(f"{url}/reinspections/999999"),
}


@pytest.mark.parametrize("action", ACTIONS)
def test_who_complained_is_shown_only_with_the_right_to_see_it(api_app, case, action):
    secrets = [*WHO.values(), case["username"]]

    def seen(*permissions):
        res = ACTIONS[action](staff(api_app, "complaints.delete", *permissions), case, f"/api/complaints/{case['id']}")
        assert res.status_code in (200, 201), res.text
        shown = res.json()["items"][0] if action == "list" else res.json()
        files = [d["filename"] for d in shown["documents"]]
        return [s for s in secrets if s in res.text], "confidential.txt" in files, shown["restricted_document_count"]

    assert seen("complaints.manage") == ([], False, 1)
    assert seen("complaints.manage", "complaints.view_private") == (secrets, True, 0)
