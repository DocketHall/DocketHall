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

"""Walking every route of the app, every file it stores, other cities, and requests that overlap."""
"""One real record of every kind that a route can name, and which kind each route names."""

import functools
import uuid
from datetime import date, timedelta

from tests.support.payments import sql, uid

PDF_SOURCES = {"agenda_document": "meeting_papers", "agenda_packet": "agendas", "agenda_minutes": "agendas",
               "notice": "city_notices", "codification": "code_sections", "record": "repository_files"}

# The first line whose address begins the route's address and that has the name in the braces says what is named:
# a table, for the number of the record there, or "table.column" for another value that identifies it.
NAMED = [
    ("/api/agendas/backlog/for-agenda", {"agenda_id": "agendas"}),
    ("/api/agendas/backlog", {"item_id": "backlog_items", "doc_id": "backlog_documents"}),
    ("/api/agendas/board-editors", {"user_id": "users"}),
    ("/api/agendas/council", {"sub_id": "council_submissions", "doc_id": "council_submission_documents"}),
    ("/api/admin/tokens", {"token_id": "personal_access_tokens"}),
    ("/api/agendas/doc-templates", {"tpl_id": "document_templates"}),
    ("/api/agendas/ordinances", {"ordinance_id": "agenda_ordinances"}),
    ("/api/agendas/templates", {"template_id": "agenda_templates"}),
    ("/api/agendas", {"agenda_id": "agendas", "item_id": "agenda_items", "doc_id": "agenda_documents",
                      "comment_id": "agenda_public_comments", "speaker_id": "agenda_speakers", "motion_id": "agenda_item_motions"}),
    ("/api/ai/permits", {"permit_id": "permits"}),
    ("/api/blog", {"category_id": "blog_categories", "post_id": "blog_posts", "slug_or_id": "blog_posts", "comment_id": "blog_comments"}),
    ("/api/calendar/spots", {"booking_id": "spot_bookings", "group_id": "spot_groups", "map_id": "spot_maps", "order_id": "spot_orders",
                             "order_number": "spot_orders.order_number", "period_id": "spot_periods", "spot_id": "spots", "entry_id": "spot_waitlist"}),
    ("/api/calendar", {"ev_id": "calendar_events", "fac_id": "reservable_facilities", "program_id": "recreation_programs",
                       "reg_id": "program_registrations", "res_id": "facility_reservations"}),
    ("/api/codification", {"chapter_id": "code_chapters", "section_id": "code_sections", "filename": "code_pictures"}),
    ("/api/complaints/assets", {"asset_id": "municipal_assets"}),
    ("/api/complaints/work-orders", {"wo_id": "public_works_orders"}),
    ("/api/complaints", {"complaint_id": "complaints", "doc_id": "complaint_documents", "reinsp_id": "complaint_reinspections"}),
    ("/api/directory", {"board_id": "city_board_members", "contact_id": "city_directory_entries", "faq_id": "city_faqs",
                        "loc_id": "city_locations", "resource_id": "city_community_resources"}),
    ("/api/docs", {"slug": "core_help_guides.slug"}),
    ("/api/fees", {"fee_id": "city_fees"}),
    ("/api/forms", {"form_id": "city_forms", "sub_id": "city_form_submissions"}),
    ("/api/gallery", {"album_id": "photo_albums", "album_ref": "photo_albums", "photo_id": "photo_items"}),
    ("/api/integrations", {"message_id": "core_outbox", "webhook_id": "outbound_webhooks"}),
    ("/api/my-account", {"address_id": "user_addresses", "token_id": "personal_access_tokens"}),
    ("/api/notices", {"notice_id": "city_notices"}),
    ("/api/pages", {"link_id": "city_quick_links", "page_id": "city_pages"}),
    ("/api/payments", {"bill_id": "municipal_bills", "reference_number": "municipal_bills.reference_number",
                       "payment_id": "unapplied_payments", "reversal_id": "payment_reversals"}),
    ("/api/pdf/remediation-requests", {"request_id": "pdf_remediation_requests"}),
    ("/api/permits/admin", {"type_id": "permit_types", "use_id": "permit_uses"}),
    ("/api/permits/compliance-programs", {"prog_id": "recurring_compliance_programs"}),
    ("/api/permits/contractors", {"contractor_id": "contractor_licenses", "doc_id": "contractor_documents"}),
    ("/api/permits/parcels", {"parcel_db_id": "permit_parcels", "parcel_pk": "permit_parcels"}),
    ("/api/permits/uses", {"use_id": "permit_uses"}),
    ("/api/permits/surveys", {"survey_id": "property_surveys"}),
    ("/api/permits", {"permit_id": "permits", "doc_id": "permit_documents", "entry_id": "permit_fee_entries", "insp_id": "permit_inspections",
                      "link_id": "permit_links", "step_id": "permit_workflow_steps", "approval_id": "permit_agency_approvals",
                      "condition_id": "permit_conditions"}),
    ("/api/records", {"req_id": "public_records_requests", "request_number": "public_records_requests.request_number",
                      "doc_id": "repository_documents", "file_id": "repository_files"}),
    ("/api/residency/verified", {"request_id": "ended_verifications"}),
    ("/api/residency", {"request_id": "address_verifications"}),
    ("/api/spending", {"approval_id": "spending_approvals", "invoice_id": "spending_invoices", "claim_id": "spending_claims"}),
    ("/api/subscriptions/bulletins", {"slug": "newsletter_issues.slug"}),
    ("/api/communications/newsletters/digests", {"issue_id": "newsletter_issues"}),
    ("/api/subscriptions", {"sub_id": "public_subscriptions"}),
    ("/api/users", {"user_id": "users"}),
    ("/api/utilities", {"account_id": "utility_accounts", "batch_id": "municipal_bills.batch_id", "bill_id": "municipal_bills"}),
]


def _pdf_with_text() -> bytes:
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Section 1. Purpose. This section says why the rules exist.")
        return pdf.tobytes()


def requests_that_say_enough(made) -> dict[str, dict]:
    """What to send where the smallest request that a route's schema accepts is refused before the record is looked for."""
    from tests.support.platform import picture

    contact = {"email": "pat@example.com"}
    checked = dict.fromkeys(("numbers_dates_checked", "headings_tables_order_checked", "alt_text_checked", "visual_keyboard_checked"), True)
    checked = {**checked, "keep_pdf_reason": "The plans need their layout."}
    return {name: {"json": body} for name, body in {
        "PATCH /api/users/{user_id}": {"title": "Clerk"},
        "PUT /api/agendas/board-editors/{user_id}": {"boards": ["City Council"]},
        "PUT /api/my-account/addresses/{address_id}": {"label": "Home", "line1": "12 Oak St", "city": "Oakridge", "state": "MN", "zip_code": "55000", "connection": "owner"},
        "PUT /api/docs/{slug}": {"title": "Guide", "body": "Text", "audience": "staff"},
        "PUT /api/pdf/companions/{source_type}/{source_id}": {"title": "Plan", "html_content": "<p>Text</p>"},
        "POST /api/pdf/companions/{source_type}/{source_id}/approve": checked,
        "PUT /api/pdf/triage/{source_type}/{source_id}": {"triage_status": "active"},
        "POST /api/pdf/reviews/{source_type}/{source_id}": {"note": "Read every page with a screen reader."},
        "PATCH /api/pdf/remediation-requests/{request_id}": {"status": "in_progress"},
        "POST /api/agendas/public/{agenda_id}/comments": {"body": "Please fix the road."},
        "POST /api/agendas/public/{agenda_id}/speakers": {"speaker_name": "Pat Doe", **contact},
        "PUT /api/agendas/{agenda_id}/my-note": {"note": "Ask about the cost."},
        "PUT /api/agendas/{agenda_id}/items/{item_id}/my-note": {"note": "Ask about the cost."},
        "POST /api/permits/{permit_id}/send-for-review": {"user_ids": [1]},
        "POST /api/permits/{permit_id}/fees/calculate": {"valuation_dollars": 1000, "add_to_ledger": True},
        "POST /api/ai/permits/{permit_id}/evaluate": {"check_type": "completeness"},
        "POST /api/complaints/{complaint_id}/nov": {
            "issuing_official": "Pat Clerk", "violation_datetime": "2026-01-01", "observed_violation": "Weeds", "required_action": "Mow", "compliance_deadline": str(date.today() + timedelta(days=30)),
        },
        "POST /api/agendas/{agenda_id}/sections/move": {"section": "New Business", "target_agenda_id": made["other_agenda"]},
        "PATCH /api/permits/parcels/{parcel_pk}": {"owner_name": "Pat Doe"},
        "PATCH /api/calendar/events/{ev_id}": {"title": "Fair"},
        "POST /api/calendar/programs/{program_id}/register": {"participant_name": "Pat Doe", "contact_email": contact["email"]},
        "POST /api/calendar/spots/orders/{order_id}/payment": {"payment_method": "cash"},
        "POST /api/calendar/spots/waitlist/{entry_id}/offer": {"period_id": made["spot_periods"], "spot_id": made["spots"], "until": "2040-01-01T00:00"},
        "POST /api/notices/public/{notice_id}/respond": {"applicant_name": "Pat Doe", "applicant_email": contact["email"]},
        "POST /api/blog/public/posts/{post_id}/comments": {"author_name": "Pat Doe", "author_email": contact["email"], "body": "Thank you."},
        "PATCH /api/utilities/accounts/{account_id}": {"notes": "Gate code"},
        "POST /api/spending/approvals/{approval_id}/decisions": {"decided_on": "2026-05-12", "reference": "Motion 4", "limit": "$5.00"},
    }.items()} | {
        "POST /api/agendas/{agenda_id}/captions": {"files": {"file": ("a.vtt", b"WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n")}},
        "POST /api/calendar/spots/public/orders/{order_number}/details": {"data": {"payload": "{}"}, "files": None},
        "POST /api/codification/sections/{section_id}/extract-pdf": {"files": {"file": ("code.pdf", _pdf_with_text(), "application/pdf")}},
        "POST /api/gallery/albums/{album_id}/photos": {
            "data": {"title": "Park", "alt_text": "A swing in the park"}, "files": {"file": ("a.png", picture(), "image/png")}},
    }


def kinds_named(op) -> dict[str, str]:
    """What each name in braces stands for. A name that is not known raises, so a new kind of record cannot be missed."""
    found = {}
    for name in op.names:
        if name in ("source_type", "source_id"):
            continue
        kinds = [kinds[name] for start, kinds in NAMED if op.template.startswith(start + "/") and name in kinds]
        if not kinds:
            raise LookupError(f"{op.name}: add what {{{name}}} is to NAMED in {__name__}, and a record of it to one_of_each()")
        found[name] = kinds[0]
    return found


@functools.cache
def _required(table):
    """The columns that must be given a value, with their types."""
    from app.db import pool

    with pool.connection() as conn:
        return [(r["column_name"], r["data_type"]) for r in conn.execute(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = %s "
            "AND is_nullable = 'NO' AND column_default IS NULL AND is_identity = 'NO'", (table,)).fetchall()]


def add(table, *, _id="id", **given):
    """A row with these values, and something plausible in every other column that needs a value. Gives its number."""
    for column, kind in _required(table):
        if column not in given:
            given[column] = {"text": f"{column} {uid()}", "date": "2040-06-01", "timestamp with time zone": "2040-06-01"}.get(kind, 1)
    names = ", ".join(f'"{name}"' for name in given)
    return sql(f"INSERT INTO {table} ({names}) VALUES ({', '.join(['%s'] * len(given))}) RETURNING {_id}", *given.values())[0]


def _file(name="plan.pdf"):
    """Stores a file and gives its key."""
    from app.tenancy import tenant_object_key

    from tests.support.platform import PDF, picture, store

    key = tenant_object_key(f"tests/{uid()}/{name}")
    store(key, picture() if name.endswith(".png") else PDF)
    return key


def _picture(section) -> str:
    """A picture in the text of a code section. Gives its name."""
    from app.tenancy import tenant_object_key

    from tests.support.platform import picture, store

    name = f"{uuid.uuid4().hex[:12]}.png"
    store(tenant_object_key(f"codification/images/{section}/{name}"), picture())
    return name


def start_numbers_at(first) -> None:
    """The next record of every kind in this city gets this number, so that it is no record's number in another city."""
    sql("SELECT count(setval(quote_ident(schemaname) || '.' || quote_ident(sequencename), %s, false)) "
        "FROM pg_sequences WHERE schemaname = current_schema()", first)


def open_everything() -> None:
    """Turn on every module and feature of the current city, as they are in the city that tests start with."""
    from app import registry
    from app.db import pool

    with pool.connection() as conn:
        conn.execute("UPDATE core_modules SET features = '{}'::jsonb, enabled = TRUE")
        for module in registry.get_all_registered_modules():
            if module.city_only:
                registry.give_module(conn, module.id)


def one_of_each(owner, member) -> dict[str, object]:  # noqa: PLR0915
    """Adds a record of every kind to the current city, unpublished where it can be, and gives what identifies each.

    `owner` (a resident) and `member` (of the council) are the users who own what people can own.
    """
    from app.credentials.crypto import encrypt_secret

    made: dict[str, object] = {"users": add("users", email="clerk@example.com", permissions='["agendas.own_boards"]')}
    made["staff"] = add("users", email="staff@example.com", role="admin")

    def new(table, **given):
        made.setdefault(table, add(table, **given))
        return made[table]

    def numbered(table, column, number, **given):
        made[f"{table}.{column}"] = number
        return new(table, **{column: number}, **given)

    def paper(table, **given):
        return new(table, filename="plan.pdf", object_key=_file(), **given)

    # agendas
    agenda = new("agendas", body="City Council", meeting_date="2040-06-01", uploaded_packet_key=_file(), uploaded_packet_name="packet.pdf",
                 uploaded_minutes_key=_file(), uploaded_minutes_name="minutes.pdf", media_url="https://example.com/a.mp4", media_type="video",
                 media_captions_vtt="WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n", media_captions_confirmed=True)
    item = new("agenda_items", agenda_id=agenda, minutes_action="Passed")  # only what passed can be adopted
    file = {"title": "Plan", "content_type": "application/pdf", "size_bytes": 500}
    paper("agenda_documents", agenda_item_id=item, **file)
    # An uploaded packet replaces the papers of its meeting, so the paper that has a web version belongs to a meeting without one.
    made["other_agenda"] = add("agendas", body="City Council", meeting_date="2040-07-01")
    other_item = add("agenda_items", agenda_id=made["other_agenda"])
    made["meeting_papers"] = add("agenda_documents", agenda_item_id=other_item, filename="plan.pdf", object_key=_file(), **file)
    made["waiting_meeting"] = add("agendas", body="City Council", meeting_date="2012-05-08", uploaded_packet_key=_file("imported/a.pdf"), uploaded_packet_name="a.pdf")
    new("agenda_public_comments", agenda_id=agenda, author_user_id=owner["id"])
    new("agenda_speakers", agenda_id=agenda)
    numbered("agenda_member_notes", "agenda_id", agenda, user_id=member["id"])
    add("agenda_board_editors", _id="user_id", user_id=made["users"], body="City Council")
    add("agenda_member_notes", agenda_item_id=item, user_id=member["id"])
    made["agenda_member_notes.agenda_item_id"] = item
    new("agenda_item_motions", agenda_item_id=item)
    new("agenda_templates")
    new("agenda_ordinances")
    new("document_templates")
    made["backlog_items"] = add("agenda_items")
    made["backlog_documents"] = add("agenda_documents", agenda_item_id=made["backlog_items"], filename="plan.pdf", object_key=_file(), **file)
    proposal = new("council_submissions", submitted_by=member["id"], submitted_username=member["username"])
    paper("council_submission_documents", submission_id=proposal, uploaded_by=member["id"], **file)

    # website
    category = new("blog_categories", is_public=False, image_key=_file("a.png"), image_filename="a.png", comment_policy="open")
    post = new("blog_posts", category_id=category, image_key=_file("a.png"), image_filename="a.png")
    new("blog_comments", post_id=post)
    form = new("city_forms", is_public=False)
    new("city_form_submissions", form_id=form)
    job = new("city_notices", category="job", is_published=False, attachment_key=_file(), attachment_filename="plan.pdf")
    new("city_notice_responses", notice_id=job)
    new("city_pages")
    new("city_fees")
    new("city_quick_links", url="https://example.com/")
    album = new("photo_albums", is_public=False)
    new("photo_items", album_id=album, object_key=_file("a.png"), content_type="image/png")
    for table in ("city_board_members", "city_directory_entries", "city_faqs", "city_locations", "city_community_resources"):
        new(table)
    new("public_subscriptions", topic="news", email="reader@example.com")
    numbered(
        "newsletter_issues",
        "slug",
        f"bulletin-{uid().lower()}",
        topic="announcements",
        subject="Weekly Update",
        window_start="2026-12-20",
        window_end="2026-12-26",
    )
    numbered("core_help_guides", "slug", f"guide-{uid().lower()}", audience="staff")

    # calendar
    new("calendar_events")
    new("facility_reservations", facility_id=new("reservable_facilities"), requester_email=owner["email"], agreement="No fires.", agreed_at="2026-01-01")
    new("program_registrations", program_id=new("recreation_programs", is_public=False), contact_email=owner["email"])
    marina = new("spot_maps", is_active=False, waitlist="everyone")
    season = new("spot_periods", price_cents=500, sales_open_at="2020-01-01", ends_at="2040-07-01", is_active=False)
    add("spot_period_maps", _id="period_id", period_id=season, map_id=marina)
    spot = new("spots", map_id=marina, group_id=new("spot_groups", map_id=marina))
    for other in ("other_spot", "third_spot"):
        made[other] = add("spots", map_id=marina, group_id=made["spot_groups"])
    order = numbered("spot_orders", "order_number", f"S-{uid()}", period_id=season, buyer_email=owner["email"], attachment_key=_file(),
                     attachment_name="plan.pdf", hold_expires_at="2040-01-01", status="awaiting_payment")
    new("spot_bookings", order_id=order, spot_id=spot, ends_at="2040-07-01")
    new("spot_waitlist", map_id=marina, joined_on="2026-01-01", email=member["email"])  # the owner buys a spot, which takes them off the list

    # city code
    new("code_revisions", section_id=(section := new("code_sections", chapter_id=new("code_chapters", is_published=False), is_published=False, body="Text.", object_key=_file())))
    made["other_section"] = add("code_sections", chapter_id=made["code_chapters"], is_published=False)
    made["code_pictures"] = _picture(section)

    # complaints
    case = new("complaints", complaint_number=f"C-{uid()}", complainant_user_id=owner["id"], complainant_username=owner["username"],
               complainant_email=owner["email"], subject_property_address="12 Elm St", ordinance_section="Sec. 4-2")
    paper("complaint_documents", complaint_id=case, uploaded_by=owner["username"], is_confidential=True)
    new("complaint_reinspections", complaint_id=case)
    new("municipal_assets")
    new("public_works_orders", photo_object_key=_file("photo.png"), photo_filename="photo.png")

    # permits
    kind = new("permit_types")
    use = new("permit_uses", permit_type_id=kind)
    permit = new("permits", permit_number=f"P-{uid()}", applicant_user_id=owner["id"], applicant_username=owner["username"],
                 applicant_email=owner["email"], permit_type_id=kind, permit_use_id=use, status="draft")
    linked = made["other_permit"] = add("permits", permit_number=f"P-{uid()}", applicant_user_id=owner["id"], applicant_username=owner["username"], permit_type_id=kind)
    paper("permit_documents", permit_id=permit, uploaded_by=owner["username"])
    new("permit_fee_entries", permit_id=permit, amount_cents=1000)
    new("permit_inspections", permit_id=permit)
    new("permit_links", source_permit_id=permit, target_permit_id=linked)
    new("permit_workflow_steps", permit_id=permit)
    new("permit_agency_approvals", permit_id=permit)
    new("permit_conditions", permit_id=permit)
    new("permit_ai_reviews", permit_id=permit, check_type="completeness")
    new("property_surveys", property_id=numbered("permit_parcels", "parcel_id", f"PID-{uid()}"), object_key=_file(), filename="plan.pdf")
    paper("contractor_documents", contractor_id=new("contractor_licenses", coi_object_key=_file(), coi_filename="plan.pdf"))
    new("recurring_compliance_programs")

    # records
    paper("repository_files", document_id=new("repository_documents"))
    numbered("public_records_requests", "request_number", f"PRR-2040-0001-{uuid.uuid4().hex[:12].upper()}", requester_email=owner["email"], fulfillment_object_key=_file(),
             fulfillment_filename="plan.pdf")
    new("pdf_remediation_requests")

    # money
    sql("INSERT INTO core_integrations (provider, enabled, api_key) VALUES ('print_mail', TRUE, %s), ('stripe', TRUE, %s) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE, api_key = EXCLUDED.api_key", encrypt_secret("key"), encrypt_secret("sk_test_key"))
    batch = made["municipal_bills.batch_id"] = f"batch-{uid()}"
    numbered("municipal_bills", "reference_number", f"UTIL-{uid()}", bill_type="utility", payer_email=owner["email"], amount_due_cents=5000,
             notice_held=True)
    sql("INSERT INTO utility_statements (bill_id, batch_id) VALUES (%s, %s)", made["municipal_bills"], batch)
    new("utility_accounts", applicant_user_id=owner["id"], status="pending")
    new("payment_reversals", kind="refund")
    new("unapplied_payments")
    approval = new("spending_approvals")
    new("spending_decisions", approval_id=approval, decided_on="2026-03-10", limit_cents=5000)
    new("spending_invoices", approval_id=approval, amount_cents=1000)
    new("spending_claims", amount_cents=1000, approved=True)

    # people and connections
    address = new("user_addresses", user_id=owner["id"], state="MN", zip_code="55000", connection="owner")
    new("personal_access_tokens", user_id=owner["id"], name="CLI", token_prefix="dh_pat_test", token_hash=f"hash-{uid()}",
        scopes='[]', access_mode="read", expires_at="2040-01-01T00:00:00Z")
    new("address_verifications", user_id=owner["id"], address_id=address, connection="owner", proof_kind="lease", proof_file_key=_file(), proof_file_name="plan.pdf")
    made["ended_verifications"] = add("address_verifications", user_id=owner["id"], status="approved", connection="renter", proof_kind="lease",
                                      expires_on="2040-01-01")
    new("core_outbox", kind="email", status="failed", payload="{}")
    new("outbound_webhooks", target_url="https://example.com/hook")
    for source, table in PDF_SOURCES.items():
        add("accessible_html_companions", source_type=source, source_id=made[table], html_content="<p>Text</p>")
        add("pdf_human_reviews", _id="source_id", source_type=source, source_id=made[table])
    return made


def publish() -> None:
    """Show the public everything that one_of_each() made and that can be public."""
    for change in (
        "agendas SET status = 'Finalized Agendas', minutes_status = 'approved'", "blog_categories SET is_public = TRUE",
        "blog_posts SET is_published = TRUE", "city_forms SET is_public = TRUE", "city_notices SET is_published = TRUE",
        "permit_uses SET is_active = TRUE", "reservable_facilities SET is_active = TRUE",
        "photo_albums SET is_public = TRUE", "recreation_programs SET is_public = TRUE", "spot_maps SET is_active = TRUE",
        "spot_periods SET is_active = TRUE", "code_chapters SET is_published = TRUE", "code_sections SET is_published = TRUE",
        "repository_documents SET is_public = TRUE", "accessible_html_companions SET status = 'approved'",
        "public_records_requests SET status = 'fulfilled'", "complaint_documents SET is_confidential = FALSE",
        "newsletter_issues SET status = 'sent', rendered_html = '<p>Weekly Update</p>'",
    ):
        sql(f"UPDATE {change}")
    # The archive serves a file only once it is archived web content.
    sql("INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exemption_type) "
        "SELECT source_type, source_id, 'archived_exempt', 'archived_web' FROM accessible_html_companions "
        "ON CONFLICT (source_type, source_id) DO UPDATE SET triage_status = 'archived_exempt', exemption_type = 'archived_web'")
