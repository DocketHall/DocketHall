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


"""What the assistant can do with this module. The work is in ``ai_assistant/``."""

from ..ai_assistant import website_tools
from ..ai_assistant.rest_actions import rest_action
from ..module_parts import AssistantTool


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
        action=rest_action("create_notice"),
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
    ),
    AssistantTool(
        name="list_notices",
        description="List or search existing City Notices, News, Bids/RFPs, and Job Postings (including drafts).",
        handler=website_tools.TOOLS["list_notices"],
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
        public_card="notices",
    ),
    AssistantTool(
        name="update_notice",
        description="Update, publish, or unpublish an existing City Notice by notice_id or title_match.",
        action=rest_action("update_notice"),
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
    ),
    AssistantTool(
        name="create_blog_post",
        description="Create a NEW City Blog article (draft or published). Do not use to publish or edit an existing post; use list_blog_posts and update_blog_post instead.",
        action=rest_action("create_blog_post"),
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
    ),
    AssistantTool(
        name="list_blog_posts",
        description="List or search existing City Blog posts (including drafts and published articles).",
        handler=website_tools.TOOLS["list_blog_posts"],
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
        public_card="blog",
    ),
    AssistantTool(
        name="update_blog_post",
        description="Update, publish, or unpublish an existing City Blog post by post_id or title_match.",
        action=rest_action("update_blog_post"),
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
    ),
    AssistantTool(
        name="update_urgent_alert",
        description="Enable, update, or clear the site-wide urgent alert banner on the public portal.",
        handler=website_tools.TOOLS["update_urgent_alert"],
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
    ),
    AssistantTool(
        name="search_portal_info",
        description="Search City Info Pages, FAQs, Public Notices, Blog Posts, and Forms for answers to resident or admin questions.",
        handler=website_tools.TOOLS["search_portal_info"],
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword(s)"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
    ),
    AssistantTool(
        name="create_directory_entry",
        description="Add a staff member, department, or elected official to the City Directory.",
        handler=website_tools.TOOLS["create_directory_entry"],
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
    ),
    AssistantTool(
        name="create_faq",
        description="Add a Frequently Asked Question to the City Directory / FAQ section.",
        handler=website_tools.TOOLS["create_faq"],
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
    ),
    AssistantTool(
        name="create_page",
        description="Create a NEW custom City Information Page. Do not use to publish or edit an existing page; use list_pages and update_page instead.",
        handler=website_tools.TOOLS["create_page"],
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
    ),
    AssistantTool(
        name="list_pages",
        description="List or search existing City Information Pages (including unpublished drafts).",
        handler=website_tools.TOOLS["list_pages"],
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
        public_card="pages",
    ),
    AssistantTool(
        name="update_page",
        description="Update, publish, or unpublish an existing City Information Page by page_id or title_match.",
        handler=website_tools.TOOLS["update_page"],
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
    ),
    AssistantTool(
        name="search_directory",
        description="Search City Directory contacts (staff, departments, elected officials).",
        handler=website_tools.TOOLS["search_directory"],
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional name, role, or department"},
            },
        },
        changes_data=False,
        public=True,
        public_card="directory",
    ),
    AssistantTool(
        name="list_forms",
        description="List or search published City Forms and Polls.",
        handler=website_tools.TOOLS["list_forms"],
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
            },
        },
        changes_data=False,
        public=True,
        public_card="forms",
    ),
    AssistantTool(
        name="update_directory_entry",
        description="Update a City Directory contact (staff, department, or official).",
        handler=website_tools.TOOLS["update_directory_entry"],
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
    ),
    AssistantTool(
        name="list_faqs",
        description="List or search City Frequently Asked Questions.",
        handler=website_tools.TOOLS["list_faqs"],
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
        public_card="directory",
    ),
    AssistantTool(
        name="update_faq",
        description="Update an existing City FAQ by faq_id.",
        handler=website_tools.TOOLS["update_faq"],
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
    ),
    AssistantTool(
        name="list_form_submissions",
        description="List citizen submissions for a City Form or Poll.",
        handler=website_tools.TOOLS["list_form_submissions"],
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
        handler=website_tools.TOOLS["update_form"],
        permissions=("forms.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "form_id": {"type": "INTEGER", "description": "Form ID from list_forms"},
                "slug": {"type": "STRING", "description": "Form slug if form_id is not known"},
                "title": {"type": "STRING", "description": "Updated form title"},
                "description": {"type": "STRING", "description": "Updated form description/instructions"},
                "fields": {"type": "ARRAY", "description": "Full updated list of form field objects (key, section, label, type, required, options)", "items": {"type": "OBJECT"}},
                "allow_anonymous": {"type": "BOOLEAN", "description": "Whether anonymous submissions are allowed"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
                "forward_emails": {"type": "STRING", "description": "Comma-separated email addresses to forward submissions to"},
                "closes_at": {"type": "STRING", "description": "Optional closing date YYYY-MM-DD, or empty string to clear"},
            },
        },
        title=lambda a: f"Update form {a.get('slug') or '#' + str(a.get('form_id', ''))}",
    ),
]
