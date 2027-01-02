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

"""Website & Communications module (Blog, Notices/Bids/Jobs, Directory/FAQs, City Pages, Forms/Polls)."""
from . import blog, directory, fees, forms, migrations, newsletters, notices, pages, parts, tools, website_check
from .directory.seats import BODY_SEATS
from .directory.queries import CITY_DEPARTMENTS, official_names
from ...registry.module_parts import (
    Account, AccountList, AlertTopic, Alerts, BackupTable, BellItems, Files, Jobs, PublicCard, PublicSite,
    StoredFiles, StoredPdfKind, StoredPdfTable,
)
from .blog import schema as blog_schema
from .blog.sample import add_sample
from .directory import schema as directory_schema
from .forms import schema as forms_schema
from .notices import schema as notices_schema
from .pages import schema as pages_schema
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from ...db.rows import Conn

BACKUP_TABLES: list[BackupTable] = [
    (
        "city_notices",
        [
            "id", "title", "category", "summary", "body", "department",
            "contact_info", "attachment_url", "attachment_key", "attachment_filename",
            "publish_at", "scheduled_publish_at", "expires_at",
            "deadline_at", "is_pinned", "is_published", "created_by",
            "created_at", "updated_at", "attachment_alt", "attachment_size_bytes", "attachment_stored_at", "notify_subscribers"],
        set(),
        True,
    ),
    (
        "city_notice_responses",
        [
            "id", "notice_id", "response_type", "applicant_name", "applicant_email",
            "applicant_phone", "organization", "cover_note", "created_at", "client_key",
        ],
        set(),
        True,
    ),
    (
        "city_directory_entries",
        [
            "id", "name", "title_role", "department", "email", "phone",
            "office_hours", "notes", "is_elected", "sort_order", "is_public", "created_at",
        ],
        set(),
        True,
    ),
    (
        "city_faqs",
        ["id", "question", "answer", "category", "sort_order", "is_public", "created_at", "updated_at"],
        set(),
        True,
    ),
    (
        "city_community_resources",
        [
            "id", "name", "category", "description", "address", "phone", "email",
            "website_url", "hours", "is_featured", "sort_order", "is_public",
            "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "city_board_members",
        [
            "id", "board_name", "seat_name", "member_name", "email",
            "term_start", "term_end", "is_vacant", "is_public", "sort_order", "notes", "created_at",
        ],
        set(),
        True,
    ),
    (
        "city_locations",
        [
            "id", "name", "category", "description", "address", "hours",
            "phone", "email", "website_url", "amenities", "ada_accessible",
            "latitude", "longitude", "sort_order", "is_public", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "city_pages",
        ["id", "slug", "title", "summary", "body", "category", "sort_order", "is_public", "updated_by", "created_at", "updated_at"],
        set(),
        True,
    ),
    (
        "city_quick_links",
        ["id", "label", "description", "url", "sort_order", "is_public", "created_at"],
        set(),
        True,
    ),
    (
        "city_fees",
        ["id", "category", "name", "fee", "note", "sort_order", "is_public", "created_at", "updated_at"],
        set(),
        True,
    ),
    ("city_link_checks", ["url", "problem", "failures", "failed_since", "checked_at"], set(), False),
    ("city_content_reviews", ["content", "reviewed_by", "reviewed_at"], set(), False),
    (
        "city_forms",
        [
            "id", "slug", "title", "form_kind", "description", "fields",
            "allow_anonymous", "show_poll_results", "closes_at", "forward_emails",
            "is_public", "sort_order", "created_by", "created_at", "updated_at",
        ],
        {"fields"},
        True,
    ),
    (
        "city_form_submissions",
        ["id", "form_id", "submitter_name", "submitter_email", "responses", "status", "staff_notes", "created_at", "voter_user_key", "voter_email_key", "forward_status", "submitter_phone"],
        {"responses"},
        True,
    ),
    (
        "blog_categories",
        [
            "id", "slug", "name", "description", "header_text", "image_key", "image_filename",
            "comment_policy", "allow_subscriptions", "rss_policy", "show_on_home",
            "sort_order", "is_public", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "blog_posts",
        [
            "id", "category_id", "slug", "title", "lead_in", "body", "tags", "author_name",
            "image_key", "image_filename", "is_featured", "is_published", "publish_at",
            "expires_at", "include_in_rss", "comment_policy_override", "created_by",
            "created_at", "updated_at", "pending_announcement", "image_alt", "image_decorative",
        ],
        {"tags"},
        True,
    ),
    (
        "blog_comments",
        [
            "id", "post_id", "author_name", "author_email", "body", "status",
            "moderated_by", "moderated_at", "created_at",
        ],
        set(),
        True,
    ),
]


def _add_demo_data(conn: Conn) -> None:
    for part in (directory_schema, pages_schema, forms_schema, blog_schema):
        part.add_demo_data(conn)


MODULE = CivicModule(
    id="communications",
    name="Website & Communications",
    description="Publish blog articles, news, bids & jobs, staff/board directory & FAQs, custom city pages, and online forms/polls.",
    position=90,
    presets={
        "starter": {"blog": True, "bids": False, "jobs": False, "resources": False, "newsletters": False},
        "standard": {"blog": True, "bids": True, "jobs": True, "resources": True, "newsletters": False},
    },
    routers=[notices.router, directory.router, pages.router, fees.router, forms.router, blog.router, newsletters.router, website_check.router],
    tables="".join(part.TABLES for part in (notices_schema, directory_schema, pages_schema, forms_schema, blog_schema)),
    add_demo_data=_add_demo_data,
    migrations=migrations.MIGRATIONS,
    folded=(Folded(("0001",), None),),
    backup_tables=BACKUP_TABLES,
    permissions=[
        {"key": "blog.manage", "label": "Manage Blog Categories, Posts & Comments"},
        {"key": "notices.manage", "label": "Manage City News, Public Notices, Bids & Jobs"},
        {"key": "directory.manage", "label": "Manage Staff/Council Directory & Public FAQs"},
        {"key": "pages.manage", "label": "Manage City Info Pages, Quick Links & Fee Schedule"},
        {"key": "forms.manage", "label": "Manage Custom Forms, Polls & Submissions"},
        {"key": "newsletters.manage", "label": "Manage Newsletters, Digests & Group Emails"},
    ],
    features=[
        {"key": "blog", "label": "Municipal Blog & Community Articles", "description": "Publish rich-text blog posts, category custom text, RSS feeds, and moderated resident comments.", "default": True, "routes": [r"^/api/blog(/|$)"]},
        {"key": "bids", "label": "Bids, RFPs & Solicitations", "description": "Publish procurement solicitations and bid deadlines.", "default": True},
        {"key": "jobs", "label": "Job Postings", "description": "Publish municipal employment openings.", "default": True},
        {"key": "resources", "label": "Community Resources & Local Businesses", "description": "Directory of local businesses, nonprofits, utilities, and schools.", "default": True, "routes": [r"^/api/directory/resources(/|$)"]},
        {"key": "newsletters", "label": "Newsletters, Digests & Group Emails", "description": "Compose branded weekly digests and email both mailing list members and DocketHall groups (users, roles, boards, and departments).", "default": False, "experimental": True, "routes": [r"^/api/communications/newsletters(/|$)"]},
    ],
    nav_groups=[
        {
            "id": "communications-staff",
            "label": "Website & Comms",
            "section_title": "Staff",
            "items": [
                {"section": "blog-manage", "label": "Blog & Articles", "permission": "blog.manage", "feature": "blog"},
                {"section": "notices-manage", "label": "News, Notices, Bids & Jobs", "permission": "notices.manage"},
                {"section": "directory-manage", "label": "Directory & Locations", "permission": "directory.manage"},
                {"section": "directory-manage/boards", "label": "Boards & Commissions", "permission": "directory.manage"},
                {"section": "directory-manage/faqs", "label": "Public FAQs", "permission": "directory.manage"},
                {"section": "pages-manage", "label": "City Pages & Quick Links", "permission": "pages.manage"},
                {"section": "pages-manage/fees", "label": "Fee Schedule", "permission": "pages.manage"},
                {"section": "website-check", "label": "Website Check", "permission": "pages.manage"},
                {"section": "forms-manage", "label": "Forms & Opinion Polls", "permission": "forms.manage"},
                {"section": "newsletters-manage", "label": "Newsletters & Groups", "permission": "newsletters.manage", "feature": "newsletters"},
            ],
        },
    ],
    rate_limits=[
        ("GET", "/api/notices/public/*/attachment$", 30, 60),
        ("GET", "/api/notices/public", 60, 60),
        ("POST", "/api/notices/public/*/respond$", 20, 60),
        ("GET", "/api/forms/public", 60, 60),
        ("POST", "/api/forms/public/*/submit$", 10, 60),
        ("GET", "/api/blog/rss.xml", 30, 60),
        ("POST", "/api/blog/public/posts/*/comments$", 20, 60),
        ("GET", "/api/pages/public", 60, 60),
        ("GET", "/api/fees/public", 60, 60),
        ("POST", "/api/website-check/links", 30, 60),
        ("GET", "/api/directory/public", 60, 60),
    ],
    public=PublicSite(
        cards=(
            PublicCard("directory", "/directory"),
            PublicCard("notices", "/notices", preview=parts.preview_notice),
            PublicCard("blog", "/blog", preview=parts.preview_post),
            PublicCard("pages", preview=parts.preview_page),
            PublicCard("fees", "/fees"),
            PublicCard("forms", preview=parts.preview_form),
            PublicCard("bids"),
            PublicCard("jobs"),
            PublicCard("resources"),
        ),
        search=parts.search,
        figures=parts.public_figures,
        accessibility_warnings=pages.accessibility_statement_warnings,
        official_names=official_names,
    ),
    account=Account(
        lists=(AccountList("form_submissions", parts.account_submissions, parts.submission_totals),),
    ),
    alerts=Alerts(
        topics=(
            AlertTopic("notices", "News, Notices & Bids", "Get notified when city news, public notices, RFPs/bids, or job postings are published.", "notices.manage"),
            AlertTopic("blog", "City Blog & Community Articles", "Get notified when new blog articles and community updates are published.", "blog.manage"),
        ),
        groups=("notices", "forms", "blog"),
        own_events=("notices_", "blog_"),
        bell=BellItems(parts.action_items),
    ),
    files=Files(
        stored=(
            StoredFiles("city_notices", "attachment_key", "City notice #{label} attachment"),
            StoredFiles("blog_categories", "image_key", "Blog category #{label} image"),
            StoredFiles("blog_posts", "image_key", "Blog post #{label} image"),
        ),
        folders={"notices": "City Notices", "blog": "Blog"},
        pdfs=(
            StoredPdfKind(
                "notice", "notices", "notices.manage", "City Notices", position=20,
                stored_in=StoredPdfTable(
                    "city_notices", "attachment_key",
                    title_sql="title",
                    filename_sql="COALESCE(NULLIF(attachment_filename, ''), 'notice.pdf')",
                    stored_column="attachment_stored_at",
                    listed_sql="LOWER(attachment_key) ~ '[.](pdf|docx?|xlsx?|pptx?)$'",
                ),
                public_url=lambda _conn, notice_id: f"/api/notices/public/{notice_id}/attachment",
                is_public=notices.is_notice_public,
                can_be_web_only=True,
            ),
        ),
    ),
    jobs=Jobs(
        daily={"website_links": website_check.check_some_links},
        minute={
            "scheduled_notices": notices.run_scheduled_publishing,
            "scheduled_blog_posts": blog.run_scheduled_publishing,
            "waiting_form_answers": forms.send_waiting_answers,
        },
    ),
    content_tables=("blog_posts",),
    add_samples=add_sample,
    assistant_tools=tools.TOOLS,
    offers=(CITY_DEPARTMENTS, BODY_SEATS),
)
