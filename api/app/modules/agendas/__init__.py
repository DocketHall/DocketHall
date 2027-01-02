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

"""Agendas & Council Submissions module definition."""
from ...registry.module_parts import (
    AlertTopic, Alerts, BackupTable, BellItems, Files, Jobs, PublicCard, PublicSite, SavedCopies, StoredFiles,
)
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from ...text.search_words import RECORD
from .preferences import MEETING_DEFAULTS
from .queries import CITY_GATHERINGS, PUBLIC_MEETINGS
from .services import AGENDA_BACKLOG, MEETING_ITEMS
from .stored_pdfs import STORED_PDFS
from .readable_copy import READABLE_COPY
from .sample import add_sample
from . import migrations, pages, schema, tools
from .document_texts import read_next_document
from .packets import make_waiting_packets
from .publishing import run_scheduled_publishing
from .routers import router
from .scan_queue import read_next_scan

BACKUP_TABLES: list[BackupTable] = [
    (
        "agendas",
        [
            "id", "title", "body", "meeting_date", "meeting_time", "status",
            "finalized_at", "created_by", "created_at", "updated_at",
            "minutes_attendance", "minutes_notes", "minutes_status",
            "media_url", "media_type", "amended_at", "cancelled_at",
            "media_transcript", "media_captions_vtt", "media_captions_name", "media_captions_confirmed",
            "uploaded_packet_key", "uploaded_packet_name", "uploaded_packet_text",
            "uploaded_minutes_key", "uploaded_minutes_name", "uploaded_minutes_text",
            "uploaded_packet_stored_at", "uploaded_minutes_stored_at",
            "scheduled_publish_at", "live_item_id", "live_board_active",
        ],
        set(),
        True,
    ),
    (
        "agenda_items",
        [
            "id", "agenda_id", "position", "title", "description", "section",
            "presenter", "recommended_motion", "fiscal_impact", "revision_status",
            "target_body", "target_date", "created_at", "todo_status", "assigned_to",
            "recurrence", "recurrence_month", "source_agenda_id", "source_item_id", "folder",
            "completed_at", "minutes_action", "minutes_motion_by", "minutes_second_by",
            "minutes_vote", "minutes_notes", "video_timestamp",
            "minutes_roll_call", "ordinance_number", "added_late_at", "minutes_vote_needed", "council_sees",
        ],
        {"minutes_roll_call"},
        True,
    ),
    (
        "agenda_item_motions",
        [
            "id", "agenda_item_id", "position", "motion", "minutes_action", "minutes_motion_by", "minutes_second_by",
            "minutes_vote", "minutes_roll_call", "minutes_vote_needed", "created_at",
        ],
        {"minutes_roll_call"},
        True,
    ),
    (
        "agenda_documents",
        [
            "id", "agenda_item_id", "position", "title", "filename",
            "content_type", "size_bytes", "sha256", "object_key",
            "uploaded_by", "created_at", "alt_text", "file_stored_at", "accessibility_ok",
        ],
        set(),
        True,
    ),
    (
        "backlog_agenda_links",
        ["backlog_item_id", "agenda_id", "created_at"],
        set(),
        False,
    ),
    (
        "agenda_board_editors",
        ["user_id", "body"],
        set(),
        False,
    ),
    (
        "agenda_member_notes",
        ["id", "user_id", "agenda_id", "agenda_item_id", "note", "updated_at"],
        set(),
        True,
    ),
    (
        "agenda_speakers",
        [
            "id", "agenda_id", "agenda_item_id", "speaker_name", "organization",
            "email", "phone", "stance", "topic_note", "queue_order", "status",
            "speaking_seconds", "created_at", "updated_at", "client_key", "cancel_token_hash",
        ],
        set(),
        True,
    ),
    (
        "agenda_status_log",
        ["id", "agenda_id", "action", "actor_username", "note", "created_at"],
        set(),
        True,
    ),
    (
        "agenda_templates",
        ["id", "name", "body", "meeting_time", "items", "created_at", "updated_at"],
        {"items"},
        True,
    ),
    (
        "document_templates",
        ["id", "name", "doc_kind", "description", "body_template", "is_system", "created_at", "updated_at"],
        set(),
        True,
    ),
    (
        "agenda_public_comments",
        [
            "id", "agenda_id", "agenda_item_id", "author_user_id", "author_name",
            "author_email", "author_address", "body", "status", "created_at", "client_key",
        ],
        set(),
        True,
    ),
    (
        "council_submissions",
        [
            "id", "submitted_by", "submitted_username", "title", "description",
            "section", "recommended_motion", "fiscal_impact", "target_agenda_id",
            "target_date", "target_note", "status", "accepted_agenda_id",
            "accepted_item_id", "reviewed_by", "reviewed_username", "review_note",
            "created_at", "reviewed_at",
        ],
        set(),
        True,
    ),
    (
        "council_submission_documents",
        [
            "id", "submission_id", "title", "filename", "content_type", "size_bytes",
            "sha256", "object_key", "uploaded_by", "uploaded_username", "approval_status", "review_note",
            "reviewed_by", "reviewed_username", "agenda_doc_id", "created_at", "reviewed_at",
        ],
        set(),
        True,
    ),
    (
        "agenda_ordinances",
        [
            "id",
            "number", "title", "code_section", "summary", "first_reading_on", "hearing_on", "hearing_notice_on",
            "hearing_proof_on", "adopted_on", "publish_as", "summary_approved_on", "published_on",
            "publication_proof_on", "code_updated_on", "effective_on", "outcome", "notes",
            "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "agenda_preferences",
        [
            "id", "include_item_cover_sheets", "include_page_numbers", "meeting_location", "meeting_time",
            "other_notes", "footer_disclosures", "bodies", "proposal_bodies", "sections", "categories", "posting_notice_hours", "updated_at",
            "official_newspaper", "hearing_notice_days", "ordinance_notice_closing", "code_update_days",
        ],
        {"bodies", "proposal_bodies", "sections", "categories"},
        False,
    ),
]

MODULE = CivicModule(
    id="agendas",
    name="Agenda Management",
    description="Create, organize, and publish meeting agendas, packets, minutes, and submissions.",
    position=10,
    presets={
        "starter": {"backlog": False, "council_submissions": False},
        "standard": {"backlog": True, "council_submissions": True},
    },
    routers=[router],
    tables=schema.TABLES,
    add_defaults=schema.add_defaults,
    migrations=migrations.MIGRATIONS,
    folded=(Folded(("0001", "0002", "0003"), None),),
    backup_tables=BACKUP_TABLES,
    readable_copy=READABLE_COPY,
    permissions=[
        {"key": "agendas.manage", "label": "Manage Agendas, Backlog & Agenda Preferences"},
        {"key": "agendas.own_boards", "label": "Manage & Publish Agendas of Their Own Boards (Choose Boards in Agenda Preferences)"},
        {"key": "agendas.view", "label": "View Published Agendas & Packets"},
        {"key": "agendas.submit", "label": "Propose Agenda Items"},
    ],
    features=[
        {"key": "backlog", "label": "Todos & Action Item Backlog", "description": "Track recurring agenda items and post-meeting action items.", "default": True, "routes": [r"^/api/agendas/backlog(/|$)", r"^/api/agendas/[^/]+/items/[^/]+/move-to-backlog$"]},
        {"key": "council_submissions", "label": "Council Member Item Proposals", "description": "Allow council/board members to submit agenda items for clerk review.", "default": True, "routes": [r"^/api/agendas/council/"]},
    ],
    nav_groups=[
        {
            "id": "agenda-management",
            "label": "Agenda Management",
            "section_title": "Staff",
            "items": [
                {"section": "agendas", "label": "Manage Agendas", "permission": "agendas.manage", "or_permission": "agendas.own_boards"},
                {"section": "agendas/queue", "label": "Proposals", "permission": "agendas.manage", "badge": "council_submissions", "feature": "council_submissions"},
                {"section": "agendas/ordinances", "label": "Ordinances", "permission": "agendas.manage"},
                {"section": "agendas/decisions", "label": "Decisions", "permission": "agendas.manage"},
                {"section": "preferences-agenda", "label": "Agenda Preferences", "permission": "agendas.manage"},
            ],
        },
        {
            "id": "agenda-council",
            "label": "Agendas",
            "section_title": "Member",
            "permission": "agendas.view",
            "items": [
                {"section": "finalized-agendas", "label": "Published Agendas", "permission": "agendas.view"},
                {"section": "decisions", "label": "Decisions", "permission": "agendas.view"},
                {"section": "council", "label": "Propose Agenda Item", "permission": "agendas.submit", "feature": "council_submissions"},
            ],
        },
    ],
    rate_limits=[
        # The papers with a proposal are counted apart from the proposals.
        ("POST", "/api/agendas/council/submissions/*/documents$", 20, 60),
        ("POST", "/api/agendas/council/submissions", 20, 60),
        ("GET", "/api/agendas/public/*/packet.pdf|packet-print.pdf|minutes.pdf$", 20, 60),
        ("GET", "/api/agendas/public/*/live-board$", 60, 60),
        ("GET", "/api/agendas/public/*/speakers$", 60, 60),
        ("POST", "/api/agendas/public/*/speakers$", 20, 60),
        ("POST", "/api/agendas/public/*/comments$", 20, 60),
        ("GET", "/api/agendas/public/*$", 60, 60),
    ],
    long_texts=[(r"PATCH /api/agendas/[0-9]+", 4 * 1024 * 1024)],
    public=PublicSite(
        cards=(PublicCard("agendas", "/agendas", preview=pages.preview_agenda),),
        search=pages.search,
        search_tier=RECORD,
        figures=pages.public_figures,
    ),
    alerts=Alerts(
        topics=(AlertTopic("agendas", "Meeting Agendas & Minutes", "Get notified when finalized meeting agendas are published.", "agendas.manage"),),
        groups=("agendas",),
        webhooks={"agenda.finalized": "Agenda Finalized / Published"},
        own_events=("agendas_", "agenda."),
        everyone_unless_chosen={"agendas_council_submission": "agendas.manage"},
        bell=BellItems(pages.action_items),
    ),
    files=Files(
        stored=(
            StoredFiles("agenda_documents", "object_key", "Agenda document: {label}", "COALESCE(NULLIF(filename, ''), NULLIF(title, ''), id::text)"),
            StoredFiles("agendas", "uploaded_packet_key", "Agenda #{label} uploaded packet"),
            StoredFiles("agendas", "uploaded_minutes_key", "Agenda #{label} uploaded minutes"),
            StoredFiles("council_submission_documents", "object_key", "Council submission: {label}", "COALESCE(NULLIF(filename, ''), id::text)"),
        ),
        folders={"agendas": "Agendas & Minutes", "backlog": "Agendas & Minutes", "submissions": "Agendas & Minutes"},
        saved_copies=(SavedCopies(r"^agendas/(\d+)/pdf_cache/[a-z0-9_]+\.pdf$", "agendas", "Finalized agenda PDF cache"),),
        pdfs=STORED_PDFS,
    ),
    jobs=Jobs(
        minute={"scheduled_agendas": run_scheduled_publishing},
        queue={"waiting_packets": make_waiting_packets, "waiting_scans": read_next_scan, "unread_attachments": read_next_document},
    ),
    content_tables=("agendas",),
    add_samples=add_sample,
    assistant_tools=tools.TOOLS,
    offers=(AGENDA_BACKLOG, MEETING_DEFAULTS, MEETING_ITEMS, PUBLIC_MEETINGS, CITY_GATHERINGS),
)
