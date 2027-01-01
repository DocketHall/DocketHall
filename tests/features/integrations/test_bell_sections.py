"""Every kind of action item the bell can show, with its wording and link."""

import re

from tests.support.payments import ok, sql
from tests.support.platform import sign_up


# Urgent first, then newest first.
STAFF = [
    ("accessibility", "Overdue a11y request", "urgent", "Accessible version of Code book", "Requested from Mo (due 2 Jan 2020) · status: open", "#pdf-accessibility/requests"),
    ("accessibility", "Web version out of date", "urgent", "Budget", "The PDF changed, so its web version is offline. Review it again and approve it.", "#pdf-accessibility"),
    ("billing", "Payment Not Credited", "urgent", "$12.50 · T-9", "Already paid", "#citations-manage"),
    ("citations", "Citation Contested", "urgent", "T-1 · Parking", "Not mine", "#citations-manage/contests?edit=contest-1"),
    ("records", "FOIA Request", "urgent", "F-1 · Minutes", "Submitted by Lee — awaiting review.", "#records-repo/foia?edit=request-1"),
    ("complaints", "311 / Work Order", "urgent", "W-1 · Road (Main)", "Pothole", "#complaints-manage/work_orders?edit=order-1"),
    ("agendas", "Agenda Proposal", "urgent", "Sidewalk", "Proposed by @pat — awaiting assignment.", "#agendas/queue"),
    ("permits", "As-Built Review", "urgent", "P-4 · 4 A St", "As-Built drawing submitted — awaiting sign-off before closing.", "#permits-review/4"),
    ("notices", "Job Application", "standard", "Clerk wanted", "Submitted by Al.", "#notices-manage?edit=responses-1"),
    ("blog", "Blog Comment", "standard", "Hello", "From Vi: Nice", "#blog-manage/comments"),
    ("permits", "New Contractor", "standard", "Elm Roofing (L-1)", "Registered online and waiting for approval.", "#contractors?edit=contractor-1"),
    ("forms", "Form Submission", "standard", "Poll", "Submitted by Jo — ready for review.", "#forms-manage/1/submissions"),
    ("calendar", "Program Reg", "standard", "G-1 · Camp", "Kid (confirmed)", "#calendar-manage/programs?edit=roster-1"),
    ("calendar", "Reservation", "standard", "R-1 · Hall (2 Jan 2030)", "Requested by Kim for Party", "#calendar-manage/reservations"),
    ("complaints", "New Complaint", "standard", "C-1 · 9 Elm", "Filed by a resident: Weeds", "#complaints-manage/1"),
    ("agendas", "Speaker Sign-Up", "standard", "Sam · Council", "Stance: In Favor — Parks", "#agendas/1/live"),
    ("agendas", "Public Comment", "standard", "Council", "From Ann: No", "#agendas/1"),
    ("permits", "Routed to You", "standard", "P-4 · 4 A St", "Zoning (Planning) — awaiting your review.", "#permits-review/4"),
    ("permits", "Feedback", "standard", "P-1 · 1 A St", "From @inspector (admin): Looks good.", "#permits-review/1"),
    ("permits", "New Permit", "standard", "P-4 · 4 A St", "Submitted by applicant — ready for intake.", "#permits-review/4"),
]

RESIDENT = [
    ("permits", "Info Needed", "urgent", "P-2 · 2 A St", "Staff requested additional information or revisions.", "#my-permits/2"),
    ("permits", "Payment Due", "urgent", "P-1 · 1 A St", "Approved — fee payment ($50.00) required to issue permit.", "#my-permits/1"),
    ("permits", "New Message", "standard", "P-1 · 1 A St", "From City Staff: Looks good.", "#my-permits/1"),
    ("permits", "Issued", "standard", "P-3 · 3 A St", "Your permit has been issued.", "#my-permits/3"),
]


def one(query, *params):
    return sql(query + " RETURNING id", *params)[0]


def seed(resident):
    """One row of everything the bell reports, each a minute newer than the last."""
    permit = (
        "INSERT INTO permits (permit_number, applicant_user_id, applicant_username, applicant_name, property_address, "
        "status, payment_status, fee_amount_cents, as_built_status) VALUES (%s, %s, 'r', %s, %s, %s, %s, %s, %s)"
    )
    who, name = resident["id"], "Rae"
    pay = one(permit, "P-1", who, name, "1 A St", "approved", "unpaid", 5000, "not_required")
    one(permit, "P-2", who, name, "2 A St", "needs_info", "unpaid", None, "not_required")
    one(permit, "P-3", who, name, "3 A St", "issued", "paid", None, "not_required")
    sent = one(permit, "P-4", who, "", "4 A St", "submitted", "unpaid", None, "under_review")
    sql("INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) "
        "VALUES (%s, 'inspector', 'admin', FALSE, 'Looks   good.')", pay)
    sql("INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status) "
        "VALUES (%s, 'Zoning', 'Planning', 'admin', 'in_progress')", sent)
    sql("INSERT INTO council_submissions (submitted_username, title, status) VALUES ('pat', 'Sidewalk', 'pending')")
    agenda = one("INSERT INTO agendas (title) VALUES ('Council')")
    sql("INSERT INTO agenda_public_comments (agenda_id, author_name, body) VALUES (%s, 'Ann', 'No')", agenda)
    sql("INSERT INTO agenda_speakers (agenda_id, speaker_name, stance, topic_note) VALUES (%s, 'Sam', 'in_favor', 'Parks')", agenda)
    sql("INSERT INTO complaints (complaint_number, status, subject_property_address, conduct_description) "
        "VALUES ('C-1', 'submitted', '9 Elm', 'Weeds')")
    sql("INSERT INTO public_works_orders (work_order_number, category, location, description, priority, status) "
        "VALUES ('W-1', 'Road', 'Main', 'Pothole', 'high', 'open')")
    hall = one("INSERT INTO reservable_facilities (name) VALUES ('Hall')")
    sql("INSERT INTO facility_reservations (reservation_number, facility_id, facility_name, event_date, requester_name, "
        "event_title, status) VALUES ('R-1', %s, 'Hall', '2030-01-02', 'Kim', 'Party', 'pending')", hall)
    program = one("INSERT INTO recreation_programs (title, start_date) VALUES ('Camp', '2030-06-01')")
    sql("INSERT INTO program_registrations (program_id, registration_number, participant_name, status) "
        "VALUES (%s, 'G-1', 'Kid', 'confirmed')", program)
    sql("INSERT INTO public_records_requests (request_number, requester_name, subject, status) "
        "VALUES ('F-1', 'Lee', 'Minutes', 'submitted')")
    form = one("INSERT INTO city_forms (slug, title) VALUES ('poll', 'Poll')")
    sql("INSERT INTO city_form_submissions (form_id, submitter_name, status) VALUES (%s, 'Jo', 'new')", form)
    sql("INSERT INTO contractor_licenses (license_number, business_name, status) VALUES ('L-1', 'Elm Roofing', 'pending'), ('L-2', 'Oak Fence', 'active')")
    category = one("INSERT INTO blog_categories (name, slug) VALUES ('News', 'news-bell')")
    post = one("INSERT INTO blog_posts (category_id, slug, title) VALUES (%s, 'hi', 'Hello')", category)
    sql("INSERT INTO blog_comments (post_id, author_name, body, status) VALUES (%s, 'Vi', 'Nice', 'pending')", post)
    notice = one("INSERT INTO city_notices (title) VALUES ('Clerk wanted')")
    sql("INSERT INTO city_notice_responses (notice_id, response_type, applicant_name) VALUES (%s, 'job_application', 'Al')", notice)
    sql("WITH bill AS (INSERT INTO municipal_bills (reference_number, bill_type, description, payment_status) "
        "VALUES ('T-1', 'citation', 'Parking', 'unpaid') RETURNING id) "
        "INSERT INTO citation_bills (bill_id, dispute_status, dispute_notes) SELECT id, 'contested', 'Not mine' FROM bill")
    sql("INSERT INTO unapplied_payments (session_id, reference_number, item_type, bill_type, amount_cents, reason, status) "
        "VALUES ('cs_1', 'T-9', 'bill', 'citation', 1250, 'Already paid', 'open')")
    sql("INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status) "
        "VALUES ('notice', 7, 'Budget', '<p>x</p>', 'stale')")
    sql("INSERT INTO pdf_remediation_requests (document_title, requester_name, status, due_at) "
        "VALUES ('Code book', 'Mo', 'open', '2020-01-02 12:00+00')")


def _without_ids(row):
    return (*row[:-1], re.sub(r"([/-])\d+", r"\1N", row[-1]))


def bell(client):
    items = ok(client.get("/api/notifications/pending"))["items"]
    # Row ids depend on what ran earlier on the same database, so links are compared without them.
    return [_without_ids((i["category"], i["badge"], i["severity"], i["title"], i["detail"], i["route"])) for i in items]


def test_every_section_of_the_bell(admin_client):
    resident = sign_up("applicant")
    seed(resident.user)
    assert bell(admin_client) == [_without_ids(row) for row in STAFF]
    assert bell(resident) == [_without_ids(row) for row in RESIDENT]
