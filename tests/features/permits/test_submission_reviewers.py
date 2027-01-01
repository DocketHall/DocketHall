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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Submitting a permit asks the reviewer named on its first step for a review, but only if that person is staff."""

import pytest

from tests.support.payments import make_permit, ok, sql, uid


@pytest.mark.parametrize(("role", "is_staff"), [("admin_staff", True), ("applicant", False), ("read_only", False), ("non_admin_staff", False)])
def test_only_staff_are_asked_to_review_a_new_permit(admin_client, applicant_client, monkeypatch, role, is_staff):
    from app.modules.permits.review import reviewers

    name = f"reviewer_{uid().lower()}"
    sql("INSERT INTO users (username, password_hash, role, email, is_active) VALUES (%s, 'x', %s, %s, TRUE)",
        name, role, f"{name}@example.com")
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", draft["id"])
    sql("UPDATE permit_types SET workflow_template = %s::jsonb",
        f'[{{"step_name": "Check", "department": "Planning", "assigned_to": "{name}"}}]')
    mailed = []
    monkeypatch.setattr(reviewers, "send_direct_email", lambda to, subject, body, **_: mailed.extend(to) or 1)
    ok(applicant_client.post(f"/api/permits/{draft['id']}/submit", json={"accepted_terms": True}))
    assert (f"{name}@example.com" in mailed) is is_staff
    # Nobody waits for a person who cannot open the permit.
    assert sql("SELECT assigned_to FROM permits WHERE id = %s", draft["id"])[0] == (name if is_staff else "")
    assert sql("SELECT assigned_to FROM permit_workflow_steps WHERE permit_id = %s", draft["id"])[0] == (name if is_staff else "")
