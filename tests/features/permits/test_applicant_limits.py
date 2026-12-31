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


"""What applicants may still add to a permit, and when only staff may."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import attach, permit_with_status, sign_up
from tests.support.questions import agree


def link(client, permit, other, relationship="related"):
    return client.post(f"/api/permits/{permit['id']}/links", json={"related_permit_id": other["id"], "relationship": relationship})


def unlink(client, permit):
    link_id = sql("SELECT id FROM permit_links WHERE source_permit_id = %s OR target_permit_id = %s", permit["id"], permit["id"])[0]
    return agree(client, "DELETE", f"/api/permits/{permit['id']}/links/{link_id}")


@pytest.mark.parametrize("status", ["denied", "withdrawn", "expired", "closed", "revoked", "cancelled"])
def test_applicants_cannot_add_to_a_finished_permit(admin_client, applicant_client, status):
    permit = permit_with_status(admin_client, applicant_client, status)
    other = make_permit(admin_client, applicant_client)
    messages = f"/api/permits/{permit['id']}/messages"
    for res in (
        attach(applicant_client, permit),
        applicant_client.post(messages, json={"body": "Hello"}),
        link(applicant_client, permit, other),
    ):
        assert res.status_code == 400 and status in res.json()["detail"]
    ok(attach(admin_client, permit), 201)
    ok(admin_client.post(messages, json={"body": "Hello"}), 201)
    ok(link(admin_client, permit, other))


@pytest.mark.parametrize("kind", ["inspections", "messages", "documents", "links"])
def test_applicants_cannot_add_without_limit(admin_client, applicant_client, monkeypatch, kind):
    from app.modules.permits import link_routes, messages
    from app.modules.permits.documents import documents
    from app.modules.permits.inspections import visits as inspections

    for module, limit in (
        (inspections, "_MAX_INSPECTIONS_PER_PERMIT"), (messages, "_MAX_MESSAGES_PER_PERMIT"),
        (documents, "MAX_DOCS_PER_PERMIT"), (link_routes, "_MAX_LINKS_PER_PERMIT"),
    ):
        assert 0 < getattr(module, limit) <= 100
        monkeypatch.setattr(module, limit, 2)
    permit = permit_with_status(admin_client, applicant_client, "issued")

    def add(client):
        if kind == "documents":
            return attach(client, permit)
        if kind == "links":
            return link(client, permit, make_permit(admin_client, applicant_client))
        return client.post(f"/api/permits/{permit['id']}/{kind}", json={"inspection_type": "Framing", "body": "Hello"})

    assert [add(applicant_client).status_code for _ in range(3)] == [200 if kind == "links" else 201] * 2 + [429]
    if kind != "documents":  # the file limit is for everyone
        assert add(admin_client).status_code in (200, 201)


@pytest.mark.parametrize(("draft", "limit"), [(True, "_MAX_DRAFTS_PER_USER"), (False, "_MAX_ACTIVE_PERMITS_PER_USER")])
def test_applicants_cannot_open_permits_without_limit(admin_client, applicant_client, monkeypatch, draft, limit):
    from app.modules.permits.applications import applying as applications

    assert 0 < getattr(applications, limit) <= 100
    monkeypatch.setattr(applications, limit, 1)
    first = make_permit(admin_client, applicant_client, save_as_draft=draft)
    body = {"permit_type_id": first["permit_type_id"], "permit_use_id": first["permit_use_id"], "applicant_name": "Alex Applicant",
            "property_address": "1 Main St", "accepted_terms": True, "save_as_draft": draft}
    assert applicant_client.post("/api/permits", json=body).status_code == 429
    ok(admin_client.post("/api/permits", json=body), 201)


@pytest.mark.parametrize("relationship", ["enables", "enabled_by"])
def test_only_staff_add_prerequisites_after_submission(admin_client, applicant_client, relationship):
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    assert link(applicant_client, permit, other, relationship).status_code == 403
    ok(link(applicant_client, permit, other))
    ok(link(admin_client, permit, other, relationship))
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    ok(link(applicant_client, draft, other, relationship))


def test_applicants_cannot_link_to_or_unlink_from_other_peoples_permits(admin_client, applicant_client, api_app):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    theirs = make_permit(admin_client, sign_up(api_app))
    assert link(applicant_client, draft, theirs).status_code == 403
    ok(link(admin_client, draft, theirs))
    assert unlink(applicant_client, draft).status_code == 403


@pytest.mark.parametrize(("draft", "relationship", "allowed"), [
    (True, "related", True), (True, "enables", False), (True, "enabled_by", False), (False, "related", False),
])
def test_applicants_can_only_remove_plain_links_from_their_drafts(admin_client, applicant_client, draft, relationship, allowed):
    permit = make_permit(admin_client, applicant_client, save_as_draft=draft)
    ok(link(admin_client, permit, make_permit(admin_client, applicant_client), relationship))
    assert unlink(applicant_client, permit).status_code == (200 if allowed else 403)
    if not allowed:
        ok(unlink(admin_client, permit))
    assert sql("SELECT count(*) FROM permit_activity_log WHERE permit_id = %s AND action = 'Unlinked Permit'", permit["id"]) == (1,)


def test_the_catalog_hides_account_codes_and_workflow_steps_from_applicants(admin_client, applicant_client):
    made = admin_client.post("/api/permits/admin/types", json={"name": "Catalog privacy"})
    assert made.status_code == 201, made.text
    use = admin_client.post("/api/permits/admin/uses", json={
        "permit_type_id": made.json()["id"], "name": "Shed", "gl_account_code": "101-4420"})
    assert use.status_code == 201, use.text

    def catalog(client):
        body = client.get("/api/permits/catalog").json()
        return (next(t for t in body["types"] if t["id"] == made.json()["id"]),
                next(u for u in body["uses"] if u["id"] == use.json()["id"]))

    staff_type, staff_use = catalog(admin_client)
    assert staff_use["gl_account_code"] == "101-4420" and "workflow_template" in staff_type
    their_type, their_use = catalog(applicant_client)
    assert "gl_account_code" not in their_use and "workflow_template" not in their_type
    assert their_type["name"] == "Catalog privacy" and their_use["name"] == "Shed"


def test_a_link_to_another_applicants_permit_shows_nothing_about_it(admin_client, applicant_client, api_app):
    mine = make_permit(admin_client, applicant_client)
    theirs = make_permit(admin_client, sign_up(api_app))
    ok(link(admin_client, mine, theirs, "enabled_by"))

    seen = ok(applicant_client.get(f"/api/permits/{mine['id']}"))
    (shown,) = seen["linked_permits"]
    assert shown["permit_number"] == "Another applicant's permit"
    assert (shown["property_address"], shown["project_name"], shown["notes"]) == ("", "", "")
    # It still counts as an unmet prerequisite.
    assert [p["link_id"] for p in seen["unmet_prerequisites"]] == [shown["link_id"]]
    (staff_view,) = ok(admin_client.get(f"/api/permits/{mine['id']}"))["linked_permits"]
    assert staff_view["permit_number"] == theirs["permit_number"]


@pytest.mark.parametrize(("status", "found"), [("active", True), ("suspended", False)])
def test_applicants_only_find_active_contractors_by_id(admin_client, applicant_client, status, found):
    (contractor,) = sql(
        "INSERT INTO contractor_licenses (license_number, business_name, status) VALUES ('MN-1', 'Acme', %s) RETURNING id", status
    )
    check = f"/api/permits/contractors/check?contractor_id={contractor}"
    assert ok(applicant_client.get(check))["matched"] is found
    assert ok(admin_client.get(check))["matched"] is True


def test_the_link_that_is_removed_is_the_one_that_was_named(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    ok(link(admin_client, draft, make_permit(admin_client, applicant_client), "enabled_by"))
    ok(link(applicant_client, draft, make_permit(admin_client, applicant_client)))
    kept, plain = sql("SELECT array_agg(id ORDER BY id) FROM permit_links")[0]
    assert agree(applicant_client, "DELETE", f"/api/permits/{draft['id']}/links/{kept}").status_code == 403
    ok(agree(applicant_client, "DELETE", f"/api/permits/{draft['id']}/links/{plain}"))
    assert sql("SELECT array_agg(id) FROM permit_links")[0] == [kept]
