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

"""The names in the audit log: what was changed, and what was done to it."""

import json

from psycopg import sql

# Two names for one thing, as older entries and the kinds of payment have them. Each is saved and shown under one name.
# The names in use are in tests/rules/audit_names.txt.
OLD_TARGETS = {
    "agenda_preferences": "preferences",
    "bill": "municipal_bills",
    "directory_board": "city_board_members",
    "directory_contact": "city_directory_entries",
    "directory_entries": "city_directory_entries",
    "directory_faq": "city_faqs",
    "directory_location": "city_locations",
    "directory_resource": "city_community_resources",
    "facility": "reservable_facilities",
    "form_submission": "city_form_submissions",
    "integration": "core_integrations",
    "municipal_bill": "municipal_bills",
    "permit": "permits",
    "program_registration": "program_registrations",
    "public_notices": "city_notices",
    "quick_link": "city_quick_links",
    "records": "repository_documents",
    "reservation": "facility_reservations",
    "spot_order": "spot_orders",
    "user": "users",
    "utility_account": "utility_accounts",
}
OLD_ACTIONS = {
    "agendas.preferences_update": "agenda.preferences_update",
    "branding.hero_deleted": "branding.hero_delete",
    "branding.hero_uploaded": "branding.hero_upload",
    "branding.logo_deleted": "branding.logo_delete",
    "branding.logo_uploaded": "branding.logo_upload",
    "complaint.deleted": "complaints.deleted",
    "complaint.document_deleted": "complaints.document_deleted",
    "complaint.document_uploaded": "complaints.document_uploaded",
    "complaint.document_visibility": "complaints.document_visibility",
    "complaint.nov_issued": "complaints.nov_issued",
    "complaint.reinspection_added": "complaints.reinspection_added",
    "complaint.updated": "complaints.updated",
    "directory.updated": "directory.contact_update",
    "faq.updated": "directory.faq_update",
    "form.updated": "form.update",
    "user.update": "user.updated",
}

# Things whose name would not mean much to staff, as the Audit Log page calls them.
CATEGORY_NAMES = {
    "municipal_bills": "Bills & Payments",
    "ai_config": "AI Settings",
    "city_faqs": "Public FAQs",
    "public_records_requests": "FOIA Requests",
}

# The log as people read it, with each entry under today's names. Some older entries have a description where the kind
# of thing belongs. Theirs is the start of the action, and the description is shown as the summary.
ENTRIES = sql.SQL(
    "(SELECT id, actor_username, COALESCE({actions}::jsonb ->> action, action) AS action, target_id, created_at, "
    "CASE WHEN target_type ~ '^[a-z0-9_.-]{{0,64}}$' THEN COALESCE({targets}::jsonb ->> target_type, target_type) "
    "ELSE split_part(action, '.', 1) END AS target_type, "
    "CASE WHEN target_type ~ '^[a-z0-9_.-]{{0,64}}$' OR summary <> '' THEN summary ELSE target_type END AS summary "
    "FROM core_audit_log) AS entries"
).format(actions=sql.Literal(json.dumps(OLD_ACTIONS)), targets=sql.Literal(json.dumps(OLD_TARGETS)))

# An entry of ENTRIES in the words of the page, and its codes as they are stored, for a search.
SHOWN_WORDS = sql.SQL(
    "concat_ws(' ', COALESCE(NULLIF(actor_username, ''), 'system'), action, translate(action, '._-', '   '), "
    "target_type, translate(target_type, '_-', '  '), {categories}::jsonb ->> target_type, target_id, summary)"
).format(categories=sql.Literal(json.dumps(CATEGORY_NAMES)))
