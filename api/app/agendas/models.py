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
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from .schema import DEFAULT_BODIES, DEFAULT_CATEGORIES, DEFAULT_SECTIONS
from ..bounded_types import validate_jsonb_payload


class AgendaIn(BaseModel):
    title: str = Field(..., max_length=500)
    body: str = Field(..., max_length=200000)
    meeting_date: date
    meeting_time: str | None = Field(default=None, max_length=64)
    template_id: int | None = None
    media_url: str | None = Field(default=None, max_length=2000)
    media_type: Literal["", "video", "audio"] | None = None


class AgendaPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    body: str | None = Field(default=None, max_length=200000)
    meeting_date: date | None = None
    meeting_time: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None, max_length=120)
    minutes_attendance: str | None = Field(default=None, max_length=20000)
    minutes_notes: str | None = Field(default=None, max_length=200000)
    media_url: str | None = Field(default=None, max_length=2000)
    media_type: Literal["", "video", "audio"] | None = None
    minutes_status: Literal["draft", "approved"] | None = None
    media_transcript: str | None = Field(default=None, max_length=500000)
    media_captions_confirmed: bool | None = None
    scheduled_publish_at: str | None = Field(default=None, max_length=64)


class ItemIn(BaseModel):
    title: str = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    section: str = Field(default="", max_length=120)
    presenter: str = Field(default="", max_length=500)
    recommended_motion: str = Field(default="", max_length=20000)
    fiscal_impact: str = Field(default="", max_length=500)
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
    target_body: str = Field(default="", max_length=200000)
    target_date: date | None = None
    todo_status: TodoStatus = "open"
    assigned_to: str = Field(default="", max_length=500)
    recurrence: RecurrenceType = "none"
    recurrence_month: int | None = None
    source_agenda_id: int | None = None
    source_item_id: int | None = None
    folder: str = Field(default="", max_length=500)


class BacklogItemPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    section: str | None = Field(default=None, max_length=120)
    presenter: str | None = Field(default=None, max_length=500)
    recommended_motion: str | None = Field(default=None, max_length=20000)
    fiscal_impact: str | None = Field(default=None, max_length=500)
    revision_status: Literal["", "revised", "addendum"] | None = None
    target_body: str | None = Field(default=None, max_length=200000)
    target_date: date | None = None
    clear_target_date: bool = False
    todo_status: TodoStatus | None = None
    assigned_to: str | None = Field(default=None, max_length=500)
    recurrence: RecurrenceType | None = None
    recurrence_month: int | None = None
    advance_recurring: bool = True
    folder: str | None = Field(default=None, max_length=500)


class MoveItemIn(BaseModel):
    target_agenda_id: int
    # Sent as "copy", which as a field name would hide BaseModel.copy.
    make_copy: bool = Field(default=False, alias="copy")


class MoveSectionIn(BaseModel):
    section: str = Field(..., max_length=120)
    target_agenda_id: int
    # Sent as "copy", which as a field name would hide BaseModel.copy.
    make_copy: bool = Field(default=False, alias="copy")


class MoveToBacklogIn(BaseModel):
    target_body: str | None = Field(default=None, max_length=200000)
    target_date: date | None = None


class ItemPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    section: str | None = Field(default=None, max_length=120)
    presenter: str | None = Field(default=None, max_length=500)
    recommended_motion: str | None = Field(default=None, max_length=20000)
    fiscal_impact: str | None = Field(default=None, max_length=500)
    revision_status: Literal["", "revised", "addendum"] | None = None
    minutes_action: str | None = Field(default=None, max_length=1000)
    minutes_motion_by: str | None = Field(default=None, max_length=20000)
    minutes_second_by: str | None = Field(default=None, max_length=1000)
    minutes_vote: str | None = Field(default=None, max_length=1000)
    minutes_notes: str | None = Field(default=None, max_length=200000)
    video_timestamp: str | None = Field(default=None, max_length=64)
    minutes_roll_call: list[dict[str, str]] | None = Field(default=None, max_length=100)
    ordinance_number: str | None = Field(default=None, max_length=500)
    direction: str | None = Field(default=None, max_length=64)
    position: int | None = None

    @field_validator("minutes_roll_call")
    @classmethod
    def _bound_roll_call(cls, v: Any) -> Any:
        return validate_jsonb_payload(v, max_bytes=32 * 1024)


class SaveTemplateIn(BaseModel):
    name: str = Field(..., max_length=500)


class ReorderItemsIn(BaseModel):
    item_ids: list[int] = Field(..., max_length=500)


class TextDocIn(BaseModel):
    title: str = Field(..., max_length=500)
    content: str = Field(..., max_length=200000)


class DocTemplateIn(BaseModel):
    name: str = Field(..., max_length=500)
    doc_kind: Literal["resolution", "ordinance", "proclamation", "memo"] = "resolution"
    description: str = Field(default="", max_length=20000)
    body_template: str = Field(..., max_length=200000)


class DocTemplatePatch(BaseModel):
    name: str | None = Field(default=None, max_length=500)
    doc_kind: Literal["resolution", "ordinance", "proclamation", "memo"] | None = None
    description: str | None = Field(default=None, max_length=20000)
    body_template: str | None = Field(default=None, max_length=200000)


class GenerateDocIn(BaseModel):
    doc_kind: Literal["resolution", "ordinance", "proclamation", "memo"] = "resolution"
    doc_number: str = Field(default="", max_length=500)
    title: str = Field(..., max_length=500)
    body: str = Field(..., max_length=200000)
    effective_date: str = Field(default="", max_length=64)
    signatory_primary: str = Field(default="Mayor", max_length=500)
    signatory_secondary: str = Field(default="City Clerk", max_length=500)


class AdoptToCodeIn(BaseModel):
    chapter_id: int
    section_number: str = Field(..., max_length=500)
    section_title: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=200000)
    ordinance_number: str = Field(default="", max_length=500)
    effective_date: str = Field(default="", max_length=64)
    change_summary: str = Field(default="", max_length=20000)
    is_published: bool = True


class DocPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    content: str | None = Field(default=None, max_length=200000)
    alt_text: str | None = Field(default=None, max_length=2000)
    position: int | None = None
    target_item_id: int | None = None


class AgendaCategoryIn(BaseModel):
    name: str = Field(..., max_length=500)
    warn_on_leave: bool = False


class GeneralPreferencesIn(BaseModel):
    """Site-wide settings. Only the fields sent are changed."""

    city_title: str = Field(default="", max_length=500)
    city_timezone: str | None = Field(default=None, max_length=64)
    alert_enabled: bool = False
    alert_level: Literal["danger", "warning", "info"] = "danger"
    alert_title: str = Field(default="", max_length=500)
    alert_message: str = Field(default="", max_length=20000)
    alert_link_url: str = Field(default="", max_length=2000)
    alert_link_label: str = Field(default="", max_length=2000)
    footer_text: str = Field(default="", max_length=20000)
    footer_important_numbers: str = Field(default="", max_length=2000)
    city_website_url: str = Field(default="", max_length=2000)
    city_website_label: str = Field(default="", max_length=500)
    directory_url: str = Field(default="", max_length=2000)
    directory_label: str = Field(default="", max_length=500)
    theme_primary: str = Field(default="#2563eb", max_length=32)
    theme_secondary: str = Field(default="#1d4ed8", max_length=32)
    theme_tint: str = Field(default="#e6f0ff", max_length=32)
    theme_bg: str = Field(default="#f3f5f8", max_length=32)
    theme_surface: str = Field(default="#ffffff", max_length=32)
    theme_header_bg: str = Field(default="#ffffff", max_length=32)
    theme_footer_bg: str = Field(default="", max_length=32)
    home_heading: str = Field(default="", max_length=500)
    home_intro_body: str = Field(default="", max_length=200000)
    home_blog_enabled: bool | None = None
    home_blog_count: int | None = None
    home_blog_style: Literal["cards", "full"] | None = None
    home_blog_position: Literal["above_services", "below_services"] | None = None
    home_blog_heading: str | None = Field(default=None, max_length=500)
    home_hidden_cards: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=200)


class AgendaPreferencesIn(BaseModel):
    include_item_cover_sheets: bool = True
    include_page_numbers: bool = True
    city_name: str = Field(default="", max_length=500)
    meeting_location: str = Field(default="", max_length=500)
    meeting_time: str = Field(default="", max_length=64)
    other_notes: str = Field(default="", max_length=20000)
    footer_disclosures: str = Field(default="", max_length=20000)
    bodies: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(list(DEFAULT_BODIES)), max_length=200)
    sections: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(list(DEFAULT_SECTIONS)), max_length=200)
    categories: list[AgendaCategoryIn] = Field(default_factory=lambda: [AgendaCategoryIn.model_validate(c) for c in DEFAULT_CATEGORIES], max_length=100)
    posting_notice_hours: int = 72

