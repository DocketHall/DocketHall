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


"""What the assistant can do with this module. The work is in ``handlers.py``."""

from ...registry.module_parts import AssistantTool, NewTitle, RecordToChange
from ...registry.tool_helpers import rest_action
from . import handlers


def _update_notice_title(a: dict) -> str:
    verb = "Publish" if a.get("is_public") is True else ("Unpublish" if a.get("is_public") is False else "Update")
    return f"{verb} notice {a.get('title') or a.get('title_match') or '#' + str(a.get('notice_id', ''))}"


def _create_blog_post_title(a: dict) -> str:
    verb = "Publish" if a.get("is_published") else "Create draft"
    return f"{verb} blog post '{a.get('title', '')}'"


def _update_blog_post_title(a: dict) -> str:
    verb = "Publish" if a.get("is_published") is True else ("Unpublish" if a.get("is_published") is False else "Update")
    return f"{verb} blog post {a.get('title') or a.get('title_match') or '#' + str(a.get('post_id', ''))}"


def _update_page_title(a: dict) -> str:
    verb = "Publish" if a.get("is_public") is True else ("Unpublish" if a.get("is_public") is False else "Update")
    return f"{verb} info page {a.get('title') or a.get('title_match') or '#' + str(a.get('page_id', ''))}"


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_notice",
        description="Create a NEW public notice, news item, bid, or job posting. Do not use to edit or publish an existing notice; use update_notice instead.",
        action=rest_action("create_notice", handlers.create_notice_tool),
        permissions=("notices.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Notice title"},
                "category": {"type": "STRING", "description": "One of: 'Notice', 'News', 'Bid / RFP', 'Job Posting'"},
                "summary": {"type": "STRING", "description": "Short summary"},
                "body": {"type": "STRING", "description": "Full notice text"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["title", "body"],
        },
        title=lambda a: f"{'Publish' if a.get('is_public') else 'Create draft'} notice '{a.get('title', '')}' ({a.get('category') or 'general'})",
        publishes="is_public",
        defaults={"category": "Notice"},
        new_title=NewTitle("city_notices", "notice", "update_notice", has_slug=False),
    ),
    AssistantTool(
        name="list_notices",
        description="List or search existing City Notices, News, Bids/RFPs, and Job Postings (including drafts).",
        handler=handlers.list_notices_tool,
        permissions=("notices.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "status": {"type": "STRING", "description": "Optional filter: 'all', 'draft', or 'published'"},
                "limit": {"type": "INTEGER", "description": "Max notices to return (default 10)"},
            },
        },
        changes_data=False,
        public=True,
        public_section=handlers.NOTICES,
    ),
    AssistantTool(
        name="update_notice",
        description="Update, publish, or unpublish an existing City Notice by notice_id or title_match.",
        action=rest_action("update_notice", handlers.update_notice_tool),
        permissions=("notices.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "notice_id": {"type": "INTEGER", "description": "Numeric ID of the notice"},
                "title_match": {"type": "STRING", "description": "Exact current title if notice_id is unknown"},
                "title": {"type": "STRING", "description": "Updated title"},
                "category": {"type": "STRING", "description": "Updated category: 'Notice', 'News', 'Bid / RFP', or 'Job Posting'"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "body": {"type": "STRING", "description": "Updated body text"},
                "is_public": {"type": "BOOLEAN", "description": "Set true to publish or false to unpublish to draft"},
            },
        },
        title=_update_notice_title,
        changes=RecordToChange("city_notices", "notice_id", "title", "is_published", "is_public", by_title=True, has_slug=False),
    ),
    AssistantTool(
        name="create_blog_post",
        description="Create a NEW City Blog article (draft or published). Do not use to publish or edit an existing post; use list_blog_posts and update_blog_post instead.",
        action=rest_action("create_blog_post", handlers.create_blog_post_tool),
        permissions=("blog.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Blog post title"},
                "summary": {"type": "STRING", "description": "Short excerpt"},
                "body": {"type": "STRING", "description": "Article body text"},
                "is_published": {"type": "BOOLEAN", "description": "Publish immediately (default false = draft)"},
            },
            "required": ["title", "body"],
        },
        features=("blog",),
        title=_create_blog_post_title,
        publishes="is_published",
        new_title=NewTitle("blog_posts", "blog post", "update_blog_post"),
    ),
    AssistantTool(
        name="list_blog_posts",
        description="List or search existing City Blog posts (including drafts and published articles).",
        handler=handlers.list_blog_posts_tool,
        permissions=("blog.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "status": {"type": "STRING", "description": "Optional filter: 'all', 'draft', or 'published'"},
                "limit": {"type": "INTEGER", "description": "Max posts to return (default 10)"},
            },
        },
        changes_data=False,
        features=("blog",),
        public=True,
        public_section=handlers.BLOG,
    ),
    AssistantTool(
        name="update_blog_post",
        description="Update, publish, or unpublish an existing City Blog post by post_id or title_match.",
        action=rest_action("update_blog_post", handlers.update_blog_post_tool),
        permissions=("blog.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "post_id": {"type": "INTEGER", "description": "Numeric ID of the blog post"},
                "title_match": {"type": "STRING", "description": "Exact current title or slug if post_id is unknown"},
                "title": {"type": "STRING", "description": "Updated post title"},
                "summary": {"type": "STRING", "description": "Updated excerpt / lead-in"},
                "body": {"type": "STRING", "description": "Updated article body"},
                "is_published": {"type": "BOOLEAN", "description": "Set true to publish or false to revert to draft"},
            },
        },
        features=("blog",),
        title=_update_blog_post_title,
        changes=RecordToChange("blog_posts", "post_id", "title", "is_published", "is_published", by_title=True),
    ),
    AssistantTool(
        name="update_urgent_alert",
        description="Enable, update, or clear the site-wide urgent alert banner on the public portal.",
        action=rest_action("update_urgent_alert", handlers.update_urgent_alert_tool),
        permissions=("settings.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "enabled": {"type": "BOOLEAN", "description": "True to show the banner, False to hide it"},
                "message": {"type": "STRING", "description": "Banner message text"},
            },
            "required": ["enabled"],
        },
        title=lambda a: f"{'Enable' if a.get('enabled') else 'Clear'} urgent alert banner" + (f": {a.get('message')}" if a.get("enabled") and a.get("message") else ""),
        defaults={"enabled": False},
        audience=lambda a: "Public: shown at the top of the public site." if a.get("enabled") else "Removes the alert from the public site.",
    ),
    AssistantTool(
        name="search_portal_info",
        description="Search City Info Pages, FAQs, Public Notices, Blog Posts, and Forms for answers to resident or admin questions.",
        handler=handlers.search_portal_info_tool,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keywords"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
    ),
    AssistantTool(
        name="create_directory_entry",
        description="Add a staff member, department, or elected official to the City Directory.",
        action=rest_action("create_directory_entry", handlers.create_directory_entry_tool),
        permissions=("directory.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Full name or office name"},
                "title_role": {"type": "STRING", "description": "Title or role (e.g. 'City Clerk', 'Councilmember')"},
                "department": {"type": "STRING", "description": "Department"},
                "email": {"type": "STRING", "description": "Email address"},
                "phone": {"type": "STRING", "description": "Phone number"},
                "is_elected": {"type": "BOOLEAN", "description": "True for elected officials"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["name"],
        },
        title=lambda a: f"Add directory contact '{a.get('name', '')}'",
        publishes="is_public",
    ),
    AssistantTool(
        name="create_faq",
        description="Add a Frequently Asked Question to the City Directory / FAQ section.",
        action=rest_action("create_faq", handlers.create_faq_tool),
        permissions=("directory.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "question": {"type": "STRING", "description": "FAQ question"},
                "answer": {"type": "STRING", "description": "FAQ answer"},
                "category": {"type": "STRING", "description": "Category (e.g. 'General', 'Permits', 'Utilities')"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["question", "answer"],
        },
        title=lambda a: f"Add FAQ: '{a.get('question', '')}'",
        publishes="is_public",
        defaults={"category": "General"},
    ),
    AssistantTool(
        name="create_page",
        description="Create a NEW custom City Information Page. Do not use to publish or edit an existing page; use list_pages and update_page instead.",
        action=rest_action("create_page", handlers.create_page_tool),
        permissions=("pages.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Page title"},
                "summary": {"type": "STRING", "description": "Short summary"},
                "body": {"type": "STRING", "description": "Page content"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["title", "body"],
        },
        title=lambda a: f"Create info page '{a.get('title', '')}'",
        publishes="is_public",
        new_title=NewTitle("city_pages", "page", "update_page"),
    ),
    AssistantTool(
        name="list_pages",
        description="List or search existing City Information Pages (including unpublished drafts).",
        handler=handlers.list_pages_tool,
        permissions=("pages.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "limit": {"type": "INTEGER", "description": "Max pages to return (default 10)"},
            },
        },
        changes_data=False,
        public=True,
        public_section=handlers.PAGES,
    ),
    AssistantTool(
        name="update_page",
        description="Update, publish, or unpublish an existing City Information Page by page_id or title_match.",
        action=rest_action("update_page", handlers.update_page_tool),
        permissions=("pages.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "page_id": {"type": "INTEGER", "description": "Numeric ID of the page"},
                "title_match": {"type": "STRING", "description": "Exact current title or slug if page_id is unknown"},
                "title": {"type": "STRING", "description": "Updated page title"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "body": {"type": "STRING", "description": "Updated page content"},
                "is_public": {"type": "BOOLEAN", "description": "Set true to publish or false to unpublish"},
            },
        },
        title=_update_page_title,
        changes=RecordToChange("city_pages", "page_id", "title", "is_public", "is_public", by_title=True),
    ),
    AssistantTool(
        name="search_directory",
        description="Search City Directory contacts (staff, departments, elected officials).",
        handler=handlers.search_directory_tool,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional name, role, or department"},
            },
        },
        changes_data=False,
        public=True,
        public_section=handlers.DIRECTORY,
    ),
    AssistantTool(
        name="list_forms",
        description="List or search published City Forms and Polls.",
        handler=handlers.list_forms_tool,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
            },
        },
        changes_data=False,
        public=True,
        public_section=handlers.FORMS,
    ),
    AssistantTool(
        name="update_directory_entry",
        description="Update a City Directory contact (staff, department, or official).",
        action=rest_action("update_directory_entry", handlers.update_directory_entry_tool),
        permissions=("directory.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "entry_id": {"type": "INTEGER", "description": "Directory entry ID"},
                "name_match": {"type": "STRING", "description": "Contact name if entry_id is unknown"},
                "title_role": {"type": "STRING", "description": "Updated title/role"},
                "department": {"type": "STRING", "description": "Updated department"},
                "email": {"type": "STRING", "description": "Updated email"},
                "phone": {"type": "STRING", "description": "Updated phone"},
                "office_hours": {"type": "STRING", "description": "Updated office hours"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
            },
        },
        title=lambda a: f"Update directory contact {a.get('name_match') or '#' + str(a.get('entry_id', ''))}",
        changes=RecordToChange("city_directory_entries", "entry_id", "name", "is_public", "is_public", name_column="name", name_arg="name_match"),
    ),
    AssistantTool(
        name="list_faqs",
        description="List or search City Frequently Asked Questions.",
        handler=handlers.list_faqs_tool,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword"},
                "limit": {"type": "INTEGER", "description": "Max FAQs (default 15)"},
            },
        },
        changes_data=False,
        public=True,
        public_section=handlers.DIRECTORY,
    ),
    AssistantTool(
        name="update_faq",
        description="Update an existing City FAQ by faq_id.",
        action=rest_action("update_faq", handlers.update_faq_tool),
        permissions=("directory.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "faq_id": {"type": "INTEGER", "description": "FAQ ID"},
                "question": {"type": "STRING", "description": "Updated question"},
                "answer": {"type": "STRING", "description": "Updated answer"},
                "category": {"type": "STRING", "description": "Updated category"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
            },
            "required": ["faq_id"],
        },
        title=lambda a: f"Update FAQ #{a.get('faq_id', '')}",
        changes=RecordToChange("city_faqs", "faq_id", "question", "is_public", "is_public"),
    ),
    AssistantTool(
        name="list_form_submissions",
        description="List citizen submissions for a City Form or Poll.",
        handler=handlers.list_form_submissions_tool,
        permissions=("forms.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "form_id": {"type": "INTEGER", "description": "Form ID from list_forms"},
                "limit": {"type": "INTEGER", "description": "Max submissions (default 15)"},
            },
            "required": ["form_id"],
        },
        changes_data=False,
    ),
    AssistantTool(
        name="update_form",
        description="Update an existing City Form or Poll (title, description, fields, forward_emails, visibility). Call list_forms first to inspect current fields before modifying.",
        action=rest_action("update_form", handlers.update_form_tool),
        permissions=("forms.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "form_id": {"type": "INTEGER", "description": "Form ID from list_forms"},
                "slug": {"type": "STRING", "description": "Form slug if form_id is not known"},
                "title": {"type": "STRING", "description": "Updated form title"},
                "description": {"type": "STRING", "description": "Updated form description/instructions"},
                "fields": {"type": "ARRAY", "description": "Full updated list of form field objects (key, section, label, type, required, options). Types name, email, phone and address ask for the sender's own details. A date field may have not_before, the key of the date field it must not be before", "items": {"type": "OBJECT"}},
                "allow_anonymous": {"type": "BOOLEAN", "description": "Whether anonymous submissions are allowed"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
                "forward_emails": {"type": "STRING", "description": "Comma-separated email addresses to forward submissions to"},
                "closes_at": {"type": "STRING", "description": "Optional closing date YYYY-MM-DD, or empty string to clear"},
            },
        },
        title=lambda a: f"Update form {a.get('slug') or '#' + str(a.get('form_id', ''))}",
        changes=RecordToChange("city_forms", "form_id", "title", "is_public", "is_public", name_column="slug", name_arg="slug"),
    ),
]
