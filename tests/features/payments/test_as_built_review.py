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
"""Deciding on an as-built drawing."""

import pytest

from tests.support.payments import clerk, make_permit, meanwhile, ok, sql
from tests.support.permits import sign_up
from tests.support.questions import agree


def review(client, permit, action="approve"):
    return agree(client, "POST", f"/api/permits/{permit['id']}/as-built/review", json={"action": action})


def drawing(permit, category="As-Built", superseded=False):
    sql("INSERT INTO permit_documents (permit_id, doc_category, title, filename, content_type, size_bytes, object_key, uploaded_by, is_superseded) "
        "VALUES (%s, %s, 'Plan', 'plan.pdf', 'application/pdf', 1, 'none', 'alex', %s)", permit["id"], category, superseded)


@pytest.mark.parametrize("documents", [[], [("Design Plans", False)], [("As-Built", True)]])
def test_nothing_is_approved_without_an_uploaded_drawing(admin_client, applicant_client, documents):
    permit = make_permit(admin_client, applicant_client)
    for category, superseded in documents:
        drawing(permit, category, superseded)
    res = review(admin_client, permit)
    assert res.status_code == 409 and "No as-built drawing" in res.json()["detail"], res.text
    assert sql("SELECT as_built_status FROM permits WHERE id = %s", permit["id"])[0] == "not_required"


def test_the_applicant_reads_what_to_revise_until_a_new_drawing_arrives(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}"
    for note in ("Show the culvert.", "Show both culverts."):
        ok(agree(admin_client, "POST", f"{url}/as-built/review", json={"action": "request_revisions", "notes": note}))
    assert ok(applicant_client.get(url))["as_built_note"] == "Show both culverts."
    drawing(permit)
    assert ok(review(admin_client, permit))["as_built_note"] == ""


def test_the_reviewer_is_checked_against_a_permit_changed_at_the_same_moment(admin_client, applicant_client):
    permit, other = make_permit(admin_client, applicant_client), make_permit(admin_client, applicant_client)
    sql("UPDATE permit_types SET as_built_approver_role = 'clerk' WHERE id = %s", other["permit_type_id"])
    staff = clerk("permits.manage")
    sql("UPDATE users SET title = 'City Engineer' WHERE username = %s", ok(staff.get("/api/me"))["username"])
    res = meanwhile("UPDATE permits SET permit_type_id = %s WHERE id = %s", (other["permit_type_id"], permit["id"]),
                    lambda: review(staff, permit))
    assert res.status_code == 403, res.text


@pytest.mark.parametrize("action", ["approve", "request_revisions"])
def test_a_decision_that_is_undone_leaves_no_audit_entry(admin_client, applicant_client, monkeypatch, action):
    from app.modules.permits import routes

    permit = make_permit(admin_client, applicant_client)
    drawing(permit)
    logged = "SELECT count(*) FROM core_audit_log WHERE action LIKE 'permits.as_built%%' AND target_id = %s"
    with monkeypatch.context() as patch:
        def fail(*_args):
            raise RuntimeError("the rest of the request failed")

        patch.setattr(routes, "resolve_applicant_email", fail)
        with pytest.raises(RuntimeError):
            review(admin_client, permit, action)
    assert sql(logged, str(permit["id"]))[0] == 0
    ok(review(admin_client, permit, action))
    assert sql(logged, str(permit["id"]))[0] == 1


@pytest.mark.parametrize(("role", "title", "job", "may"), [
    ("admin", "", "city_engineer", True),
    ("admin_staff", "Assistant City Engineer", "city_engineer", True),
    ("admin_staff", "Planner", "city_engineer", False),
    ("admin_staff", "", "clerk", True),
    ("non_admin_staff", "", "clerk", False),
])
def test_the_screen_names_exactly_those_who_may_decide(admin_client, applicant_client, api_app, role, title, job, may):
    """The review queue offered the decision to everyone, and the server then refused them."""
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permit_types SET as_built_approver_role = %s WHERE id = %s", job, permit["permit_type_id"])
    drawing(permit)
    person = sign_up(api_app, role, "permits.manage", title=title)
    url = f"/api/permits/{permit['id']}"
    assert (person.user["username"] in ok(person.get(url))["as_built_deciders"]) is may
    assert review(person, permit).status_code == (200 if may else 403)
    assert ok(applicant_client.get(url))["as_built_deciders"] == []
