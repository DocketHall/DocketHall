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
import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from ...values.bounded_types import RequiredText, TypedDay, validate_jsonb_payload
from .schema import DEFAULT_BODIES, DEFAULT_CATEGORIES, DEFAULT_PROPOSAL_BODIES, DEFAULT_SECTIONS
from .values import MediaType, MinutesStatus, RevisionStatus, TemplateKind, VoteNeeded
from .values import Recurrence


class AgendaIn(BaseModel):
    title: RequiredText = Field(..., max_length=500)
    body: RequiredText = Field(..., max_length=200000)
    meeting_date: TypedDay
    meeting_time: str | None = Field(default=None, max_length=64)
    template_id: int | None = None
    media_url: str | None = Field(default=None, max_length=500)
    media_type: MediaType | None = None


class AgendaPatch(BaseModel):
    title: RequiredText | None = Field(default=None, max_length=500)
    body: str | None = Field(default=None, max_length=200000)
    meeting_date: TypedDay | None = None
    meeting_time: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None, max_length=120)
    minutes_attendance: str | None = Field(default=None, max_length=20000)
    minutes_notes: str | None = Field(default=None, max_length=200000)
    media_url: str | None = Field(default=None, max_length=500)
    media_type: MediaType | None = None
    minutes_status: MinutesStatus | None = None
    media_transcript: str | None = Field(default=None, max_length=500000)
    media_captions_confirmed: bool | None = None
    scheduled_publish_at: str | None = Field(default=None, max_length=64)


class ItemIn(BaseModel):
    title: RequiredText = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    section: str = Field(default="", max_length=120)
    presenter: str = Field(default="", max_length=500)
    recommended_motion: str = Field(default="", max_length=20000)
    fiscal_impact: str = Field(default="", max_length=500)
    revision_status: RevisionStatus = ""


RecurrenceType = Recurrence
TodoStatus = Literal["open", "in_progress", "done"]


class BacklogItemIn(ItemIn):
    target_body: str = Field(default="", max_length=200000)
    target_date: TypedDay | None = None
    todo_status: TodoStatus = "open"
    assigned_to: str = Field(default="", max_length=500)
    recurrence: RecurrenceType = "none"
    recurrence_month: int | None = None
    source_agenda_id: int | None = None
    source_item_id: int | None = None
    # Shown to council members beside the decision on the item it comes from.
    council_sees: bool = False
    folder: str = Field(default="", max_length=500)


class BacklogItemPatch(BaseModel):
    title: RequiredText | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    section: str | None = Field(default=None, max_length=120)
    presenter: str | None = Field(default=None, max_length=500)
    recommended_motion: str | None = Field(default=None, max_length=20000)
    fiscal_impact: str | None = Field(default=None, max_length=500)
    revision_status: RevisionStatus | None = None
    target_body: str | None = Field(default=None, max_length=200000)
    target_date: TypedDay | None = None
    clear_target_date: bool = False
    todo_status: TodoStatus | None = None
    assigned_to: str | None = Field(default=None, max_length=500)
    recurrence: RecurrenceType | None = None
    recurrence_month: int | None = None
    advance_recurring: bool = True
    council_sees: bool | None = None
    folder: str | None = Field(default=None, max_length=500)


class MoveItemIn(BaseModel):
    target_agenda_id: int
    # Sent as "copy", which as a field name would hide BaseModel.copy.
    make_copy: bool = Field(default=False, alias="copy")


class MoveSectionIn(BaseModel):
    section: RequiredText = Field(..., max_length=120)
    target_agenda_id: int
    # Sent as "copy", which as a field name would hide BaseModel.copy.
    make_copy: bool = Field(default=False, alias="copy")


class MoveToBacklogIn(BaseModel):
    target_body: str | None = Field(default=None, max_length=200000)
    target_date: TypedDay | None = None


# What a member can have done in a roll call, and its name in the minutes.
VOTES = {"aye": "Aye", "nay": "Nay", "abstain": "Abstain", "absent": "Absent"}


class VotePatch(BaseModel):
    """What the minutes say of one motion: who moved it, who voted how, and what came of it."""

    minutes_action: str | None = Field(default=None, max_length=1000)
    minutes_motion_by: str | None = Field(default=None, max_length=20000)
    minutes_second_by: str | None = Field(default=None, max_length=1000)
    minutes_vote: str | None = Field(default=None, max_length=1000)
    minutes_roll_call: list[dict[str, str]] | None = Field(default=None, max_length=100)
    minutes_vote_needed: VoteNeeded | None = None

    @field_validator("minutes_roll_call")
    @classmethod
    def _read_roll_call(cls, v: list[dict[str, str]] | None) -> list[dict[str, str]] | None:
        """The votes as they are stored. A member without a vote is left out."""
        validate_jsonb_payload(v, max_bytes=32 * 1024)
        if v is None:
            return None
        entries = [{key: str(entry.get(key) or "").strip() for key in ("member", "vote")} for entry in v]
        cast = [{**entry, "vote": entry["vote"].lower()} for entry in entries if entry["vote"]]
        for entry in cast:
            if entry["vote"] not in VOTES:
                raise ValueError(f"“{entry['vote']}” is not a vote. Choose aye, nay, abstain or absent.")
            if not entry["member"]:
                raise ValueError("Enter the name of the member who voted")
        return cast


class MotionIn(VotePatch):
    """A further motion on an item, besides the one that the item itself keeps."""

    motion: RequiredText = Field(..., max_length=2000)


class MotionPatch(VotePatch):
    motion: RequiredText | None = Field(default=None, max_length=2000)


class ItemPatch(VotePatch):
    title: RequiredText | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    section: str | None = Field(default=None, max_length=120)
    presenter: str | None = Field(default=None, max_length=500)
    recommended_motion: str | None = Field(default=None, max_length=20000)
    fiscal_impact: str | None = Field(default=None, max_length=500)
    revision_status: RevisionStatus | None = None
    minutes_notes: str | None = Field(default=None, max_length=200000)
    # What the public page can jump to: "12:30", "1:02:30", or seconds.
    video_timestamp: str | None = Field(default=None, max_length=64)
    ordinance_number: str | None = Field(default=None, max_length=500)
    direction: str | None = Field(default=None, max_length=64)
    position: int | None = None

    @field_validator("video_timestamp")
    @classmethod
    def _is_a_time_in_the_video(cls, value: str | None) -> str | None:
        if value is None or re.fullmatch(r"([0-9]+(:[0-5]?[0-9]){0,2})?", value.strip()):
            return value
        raise ValueError("Enter a time in the video, such as 12:30 or 1:02:30")


class SaveTemplateIn(BaseModel):
    name: RequiredText = Field(..., max_length=500)


class ReorderItemsIn(BaseModel):
    item_ids: list[int] = Field(..., max_length=500)


class TextDocIn(BaseModel):
    title: RequiredText = Field(..., max_length=500)
    content: RequiredText = Field(..., max_length=200000)


class DocTemplateIn(BaseModel):
    name: RequiredText = Field(..., max_length=500)
    doc_kind: TemplateKind = "resolution"
    description: str = Field(default="", max_length=20000)
    body_template: RequiredText = Field(..., max_length=200000)


class DocTemplatePatch(BaseModel):
    name: RequiredText | None = Field(default=None, max_length=500)
    doc_kind: TemplateKind | None = None
    description: str | None = Field(default=None, max_length=20000)
    body_template: RequiredText | None = Field(default=None, max_length=200000)


class GenerateDocIn(BaseModel):
    doc_kind: TemplateKind = "resolution"
    doc_number: str = Field(default="", max_length=500)
    title: RequiredText = Field(..., max_length=500)
    body: RequiredText = Field(..., max_length=200000)
    effective_date: str = Field(default="", max_length=64)
    signatory_primary: str = Field(default="Mayor", max_length=500)
    signatory_secondary: str = Field(default="City Clerk", max_length=500)


class AdoptToCodeIn(BaseModel):
    chapter_id: int
    section_number: RequiredText = Field(..., max_length=500)
    section_title: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=200000)
    ordinance_number: str = Field(default="", max_length=500)
    effective_date: str = Field(default="", max_length=64)
    change_summary: str = Field(default="", max_length=20000)
    is_published: bool = True


class DocPatch(BaseModel):
    title: RequiredText | None = Field(default=None, max_length=500)
    content: RequiredText | None = Field(default=None, max_length=200000)
    alt_text: str | None = Field(default=None, max_length=2000)
    position: int | None = None
    target_item_id: int | None = None


class AgendaCategoryIn(BaseModel):
    name: str = Field(..., max_length=500)
    warn_on_leave: bool = False


class AgendaPreferencesIn(BaseModel):
    include_item_cover_sheets: bool = True
    include_page_numbers: bool = True
    city_name: str = Field(default="", max_length=500)
    meeting_location: str = Field(default="", max_length=500)
    meeting_time: str = Field(default="", max_length=64)
    other_notes: str = Field(default="", max_length=20000)
    footer_disclosures: str = Field(default="", max_length=20000)
    bodies: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(list(DEFAULT_BODIES)), max_length=200)
    proposal_bodies: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(DEFAULT_PROPOSAL_BODIES), max_length=200)
    sections: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(list(DEFAULT_SECTIONS)), max_length=200)
    categories: list[AgendaCategoryIn] = Field(default_factory=lambda: [AgendaCategoryIn.model_validate(c) for c in DEFAULT_CATEGORIES], max_length=100)
    posting_notice_hours: int = Field(default=72, ge=0, le=720)
    official_newspaper: str = Field(default="", max_length=500)
    hearing_notice_days: int = Field(default=10, ge=0, le=365)
    ordinance_notice_closing: str = Field(default="", max_length=2000)
    code_update_days: int = Field(default=0, ge=0, le=365)


class PublishPastMeetingsIn(BaseModel):
    agenda_ids: list[int] = Field(..., min_length=1, max_length=100)
    approve_minutes: bool = False
    # Why an administrator publishes PDFs that fail the accessibility checks.
    reason: str = Field(default="", max_length=500)


class PastFileNamesIn(BaseModel):
    names: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(..., min_length=1, max_length=200)
