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


"""Who sees which waiting work under the gavel."""

import pytest

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import sign_up

WORK = {
    "permits": [("permit-submitted-", "INSERT INTO permits (permit_number, status) VALUES (%(ref)s, 'submitted')")],
    "agendas": [("agenda-proposal-", "INSERT INTO council_submissions (submitted_username, title, status) VALUES ('m', 'Budget', 'pending')")],
    "complaints": [
        ("complaint-", "INSERT INTO complaints (complaint_number, status) VALUES (%(ref)s, 'submitted')"),
        ("work-order-", "INSERT INTO public_works_orders (work_order_number, description, status) VALUES (%(ref)s, 'Pothole', 'open')"),
    ],
    "reservations": [("reservation-", "WITH f AS (INSERT INTO reservable_facilities (name) VALUES (%(ref)s) RETURNING id) "
                  "INSERT INTO facility_reservations (reservation_number, facility_id, event_date, requester_name, status) "
                  "SELECT %(ref)s, id, CURRENT_DATE, 'Alex', 'pending' FROM f")],
    "records": [("foia-", "INSERT INTO public_records_requests (request_number, requester_name, subject, status) "
                 "VALUES (%(ref)s, 'Alex', 'Budget', 'submitted')")],
    "communications": [
        ("form-sub-", "WITH f AS (INSERT INTO city_forms (slug, title) VALUES (%(ref)s, 'Form') RETURNING id) "
         "INSERT INTO city_form_submissions (form_id, status) SELECT id, 'new' FROM f"),
        ("blog-comment-", "WITH c AS (INSERT INTO blog_categories (slug, name) VALUES (%(ref)s, %(ref)s) RETURNING id), "
         "p AS (INSERT INTO blog_posts (category_id, slug, title) SELECT id, %(ref)s, 'News' FROM c RETURNING id) "
         "INSERT INTO blog_comments (post_id, author_name, body, status) SELECT id, 'Alex', 'Hi', 'pending' FROM p"),
        ("notice-resp-", "WITH n AS (INSERT INTO city_notices (title) VALUES ('Bids') RETURNING id) "
         "INSERT INTO city_notice_responses (notice_id, applicant_name) SELECT id, 'Alex' FROM n"),
    ],
    "citations": [("citation-contested-", "WITH b AS (INSERT INTO municipal_bills (reference_number, bill_type, amount_due_cents, payment_status) "
                   "VALUES (%(ref)s, 'citation', 2500, 'unpaid') RETURNING id) "
                   "INSERT INTO citation_bills (bill_id, dispute_status) SELECT id, 'contested' FROM b")],
}


def waiting(client):
    return [item["key"] for item in ok(client.get("/api/notifications/pending"))["items"]]


@pytest.mark.parametrize("module", WORK)
def test_a_module_that_is_off_shows_no_waiting_work(admin_client, monkeypatch, module):
    from app import registry
    from app.db import pool

    with pool.connection() as conn:
        for _, query in WORK[module]:
            conn.execute(query, {"ref": uid()})
    enabled = set(WORK) | {"payments"}
    monkeypatch.setattr(registry, "get_enabled_module_ids", lambda: enabled)
    for prefix, _ in WORK[module]:
        assert any(key.startswith(prefix) for key in waiting(admin_client)), prefix
    enabled.discard(module)
    for prefix, _ in WORK[module]:
        assert not any(key.startswith(prefix) for key in waiting(admin_client)), prefix


@pytest.mark.parametrize(("role", "permissions", "sees_it"), [
    ("non_admin_staff", ["permits.manage"], True), ("non_admin_staff", [], False), ("applicant", ["permits.manage"], False),
])
def test_review_steps_show_only_to_permit_staff(admin_client, applicant_client, api_app, role, permissions, sees_it):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role, *permissions)
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Check"}), 201)
    # Nobody else can be chosen now, but a person may have lost the permission since.
    sql("UPDATE permit_workflow_steps SET assigned_to = %s WHERE permit_id = %s", person.user["username"], permit["id"])
    assert any(key.startswith("permit-step-") for key in waiting(person)) == sees_it


@pytest.mark.parametrize(("title", "sees_it"), [("Fire", True), ("%", False), ("F_re", False), ("R_D", True)])
def test_a_job_title_matches_departments_as_plain_text(admin_client, applicant_client, api_app, title, sees_it):
    permit = make_permit(admin_client, applicant_client)
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Check", "department": "Fire and R_D"}), 201)
    person = sign_up(api_app, "non_admin_staff", "permits.manage", title=title)
    assert any(key.startswith("permit-step-") for key in waiting(person)) == sees_it
