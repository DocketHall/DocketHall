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

"""Staff agenda management and supporting document object storage."""
"""Pydantic request and response models for the agendas module."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .schema import DEFAULT_BODIES, DEFAULT_CATEGORIES, DEFAULT_SECTIONS


class AgendaIn(BaseModel):
    title: str
    body: str
    meeting_date: date
    meeting_time: str | None = None
    template_id: int | None = None
    media_url: str | None = None
    media_type: Literal["", "video", "audio"] | None = None


class AgendaPatch(BaseModel):
    title: str | None = None
    body: str | None = None
    meeting_date: date | None = None
    meeting_time: str | None = None
    status: str | None = None
    minutes_attendance: str | None = None
    minutes_notes: str | None = None
    media_url: str | None = None
    media_type: Literal["", "video", "audio"] | None = None
    minutes_status: Literal["draft", "approved"] | None = None
    scheduled_publish_at: str | None = None


class ItemIn(BaseModel):
    title: str
    description: str = ""
    section: str = ""
    presenter: str = ""
    recommended_motion: str = ""
    fiscal_impact: str = ""
    revision_status: Literal["", "revised", "addendum"] = ""


RecurrenceType = Literal[
    "none",
    "every_agenda",
    "monthly",
    "quarterly",
    "yearly",
    "first_agenda_month",
]
TodoStatus = Literal["open", "in_progress", "done"]


class BacklogItemIn(ItemIn):
    target_body: str = ""
    target_date: date | None = None
    todo_status: TodoStatus = "open"
    assigned_to: str = ""
    recurrence: RecurrenceType = "none"
    recurrence_month: int | None = None
    source_agenda_id: int | None = None
    source_item_id: int | None = None
    folder: str = ""


class BacklogItemPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    section: str | None = None
    presenter: str | None = None
    recommended_motion: str | None = None
    fiscal_impact: str | None = None
    revision_status: Literal["", "revised", "addendum"] | None = None
    target_body: str | None = None
    target_date: date | None = None
    clear_target_date: bool = False
    todo_status: TodoStatus | None = None
    assigned_to: str | None = None
    recurrence: RecurrenceType | None = None
    recurrence_month: int | None = None
    advance_recurring: bool = True
    folder: str | None = None


class MoveItemIn(BaseModel):
    target_agenda_id: int
    copy: bool = False


class MoveSectionIn(BaseModel):
    section: str
    target_agenda_id: int
    copy: bool = False


class MoveToBacklogIn(BaseModel):
    target_body: str | None = None
    target_date: date | None = None


class ItemPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    section: str | None = None
    presenter: str | None = None
    recommended_motion: str | None = None
    fiscal_impact: str | None = None
    revision_status: Literal["", "revised", "addendum"] | None = None
    minutes_action: str | None = None
    minutes_motion_by: str | None = None
    minutes_second_by: str | None = None
    minutes_vote: str | None = None
    minutes_notes: str | None = None
    video_timestamp: str | None = None
    minutes_roll_call: list[dict[str, str]] | None = None
    ordinance_number: str | None = None
    direction: str | None = None  # "up" | "down"
    position: int | None = None


class SaveTemplateIn(BaseModel):
    name: str


class ReorderItemsIn(BaseModel):
    item_ids: list[int]


class TextDocIn(BaseModel):
    title: str
    content: str


class DocTemplateIn(BaseModel):
    name: str
    doc_kind: Literal["resolution", "ordinance", "proclamation", "memo"] = "resolution"
    description: str = ""
    body_template: str


class DocTemplatePatch(BaseModel):
    name: str | None = None
    doc_kind: Literal["resolution", "ordinance", "proclamation", "memo"] | None = None
    description: str | None = None
    body_template: str | None = None


class GenerateDocIn(BaseModel):
    doc_kind: Literal["resolution", "ordinance", "proclamation", "memo"] = "resolution"
    doc_number: str = ""
    title: str
    body: str
    effective_date: str = ""
    signatory_primary: str = "Mayor"
    signatory_secondary: str = "City Clerk"


class AdoptToCodeIn(BaseModel):
    chapter_id: int
    section_number: str
    section_title: str = ""
    body: str = ""
    ordinance_number: str = ""
    effective_date: str = ""
    change_summary: str = ""
    is_published: bool = True


class DocPatch(BaseModel):
    title: str | None = None
    content: str | None = None
    position: int | None = None
    target_item_id: int | None = None


class AgendaCategoryIn(BaseModel):
    name: str
    warn_on_leave: bool = False


class GeneralPreferencesIn(BaseModel):
    city_title: str = ""
    alert_enabled: bool = False
    alert_level: Literal["danger", "warning", "info"] = "danger"
    alert_title: str = ""
    alert_message: str = ""
    alert_link_url: str = ""
    alert_link_label: str = ""
    footer_text: str = ""
    city_website_url: str = ""
    city_website_label: str = ""
    directory_url: str = ""
    directory_label: str = ""
    theme_primary: str = "#2563eb"
    theme_secondary: str = "#1d4ed8"
    theme_tint: str = "#e6f0ff"
    theme_bg: str = "#f3f5f8"
    theme_surface: str = "#ffffff"
    theme_header_bg: str = "#ffffff"
    home_heading: str = ""
    home_intro_body: str = ""
    home_blog_enabled: bool | None = None
    home_blog_count: int | None = None
    home_blog_style: Literal["cards", "full"] | None = None
    home_blog_position: Literal["above_services", "below_services"] | None = None
    home_blog_heading: str | None = None
    home_hidden_cards: list[str] | None = None


class AgendaPreferencesIn(BaseModel):
    include_item_cover_sheets: bool = True
    include_page_numbers: bool = True
    city_name: str = ""
    meeting_location: str = ""
    meeting_time: str = ""
    other_notes: str = ""
    footer_disclosures: str = ""
    bodies: list[str] = list(DEFAULT_BODIES)
    sections: list[str] = list(DEFAULT_SECTIONS)
    categories: list[AgendaCategoryIn] = [AgendaCategoryIn(**c) for c in DEFAULT_CATEGORIES]
    posting_notice_hours: int = 72

