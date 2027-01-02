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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ...answers import LEFT_OUT, Answer
from .answers import RollCallVoteOut
from ...site_settings.values import HomeBlogPosition, HomeBlogStyle
from .values import (AgendaCommentStatus, DocumentApproval, DocumentType, MediaType, MinutesStatus, PastFileKind, ReadinessFix, Recurrence, RevisionStatus, SpeakerStance, SpeakerStatus, SubmissionStatus, TemplateKind, TodoStatus, VoteNeeded, OrdinanceOutcome, PublishAs)


class UploadCheckOut(Answer):
    policy: str
    reason: str
    override: str
    compliant: bool
    score: int = LEFT_OUT


class AgendaDocumentOut(Answer):
    id: int
    position: int
    title: str
    filename: str
    content_type: str
    doc_type: DocumentType
    size_bytes: int
    sha256: str
    object_key: str
    created_at: str
    upload_check: UploadCheckOut | None = None
    alt_text: str = LEFT_OUT
    has_web_version: bool = LEFT_OUT
    needs_accessibility_fix: bool = LEFT_OUT


class BacklogItemOut(Answer):
    id: int
    position: int
    title: str
    description: str
    section: str
    presenter: str
    recommended_motion: str
    fiscal_impact: str
    revision_status: RevisionStatus
    target_body: str
    target_date: str | None
    todo_status: TodoStatus
    assigned_to: str
    recurrence: Recurrence
    recurrence_month: int | None
    source_agenda_id: int | None
    source_agenda_title: str
    source_item_id: int | None
    council_sees: bool
    completed_at: str | None
    created_at: str
    folder: str
    documents: list[AgendaDocumentOut]


class AgendaActivityLogOut(Answer):
    id: int
    action: str
    actor: str
    note: str
    created_at: str


class StaffRollCallVoteOut(Answer):
    vote: str
    member: str


class AgendaMotionOut(Answer):
    """A further motion on an item, besides the one that the item itself keeps."""

    id: int
    position: int
    motion: str
    minutes_action: str
    minutes_motion_by: str
    minutes_second_by: str
    minutes_vote: str
    minutes_roll_call: list[StaffRollCallVoteOut]
    minutes_vote_needed: VoteNeeded


class AgendaItemOut(Answer):
    id: int
    position: int
    title: str
    description: str
    section: str
    presenter: str
    recommended_motion: str
    fiscal_impact: str
    revision_status: RevisionStatus
    minutes_action: str
    minutes_motion_by: str
    minutes_second_by: str
    minutes_vote: str
    minutes_notes: str
    video_timestamp: str
    minutes_roll_call: list[StaffRollCallVoteOut]
    minutes_vote_needed: VoteNeeded
    motions: list[AgendaMotionOut]
    ordinance_number: str
    added_late: bool
    documents: list[AgendaDocumentOut]


class AgendaDetailOut(Answer):
    id: int
    title: str
    body: str
    meeting_date: str | None
    meeting_time: str
    status: str
    finalized_at: str | None
    finalized_date: str
    created_at: str
    updated_at: str
    minutes_attendance: str
    minutes_notes: str
    media_url: str
    media_type: MediaType
    media_transcript: str
    media_captions_name: str
    media_captions_confirmed: bool
    has_transcript: bool
    has_captions: bool
    minutes_status: MinutesStatus
    amended_at: str | None
    cancelled_at: str | None
    has_uploaded_packet: bool
    uploaded_packet_key: str
    uploaded_packet_name: str
    has_uploaded_minutes: bool
    uploaded_minutes_key: str
    uploaded_minutes_name: str
    live_item_id: int | None
    live_board_active: bool
    scheduled_publish_at: str | None
    items: list[AgendaItemOut]
    activity_log: list[AgendaActivityLogOut]
    upload_check: UploadCheckOut | None = None
    new_item_id: int = LEFT_OUT
    rental_warning: str = LEFT_OUT
    files_left: int = LEFT_OUT


class StaffAgendaCommentOut(Answer):
    id: int
    agenda_item_id: int | None
    item_position: int | None
    item_title: str
    author_name: str
    author_email: str
    author_address: str
    body: str
    status: AgendaCommentStatus
    created_at: str
    author_username: str


class CommentModeratedOut(Answer):
    id: int
    status: str


class CouncilTargetAgendaOut(Answer):
    id: int
    title: str
    body: str
    meeting_date: str | None


class SubmittedDocumentOut(Answer):
    id: int
    title: str
    filename: str
    size_bytes: int
    approval_status: DocumentApproval
    review_note: str = LEFT_OUT
    uploaded_username: str
    created_at: str
    upload_check: UploadCheckOut | None = None


class CouncilSubmissionDetailOut(Answer):
    id: int
    submitted_username: str
    submitted_name: str
    title: str
    description: str
    section: str
    recommended_motion: str
    fiscal_impact: str
    target_date: str | None
    target_note: str
    status: SubmissionStatus
    accepted_agenda_id: int | None
    item_removed: bool
    accepted_agenda_title: str | None
    accepted_agenda_date: str | None
    reviewed_username: str
    review_note: str
    created_at: str
    reviewed_at: str | None
    target_agenda_id: int | None
    target_agenda_title: str | None
    target_agenda_date: str | None
    documents: list[SubmittedDocumentOut]


class CouncilSubmissionOut(Answer):
    id: int
    submitted_username: str = LEFT_OUT
    title: str
    description: str
    section: str
    recommended_motion: str
    fiscal_impact: str
    target_agenda_id: int | None
    target_date: str | None
    target_note: str
    status: str
    created_at: str | None = None


class SubmissionStatusOut(Answer):
    status: str


class AdoptedToCodeOut(Answer):
    status: str
    action: str
    section_id: int
    chapter_id: int
    section_number: str
    ordinance_ref: str
    effective_date: str


class FiledInRecordsOut(Answer):
    record_id: int
    doc_number: str
    category: str
    title: str
    copied_files: int


class AgendaSpeakerOut(Answer):
    id: int
    agenda_id: int
    agenda_item_id: int | None
    speaker_name: str
    organization: str
    stance: SpeakerStance
    topic_note: str
    queue_order: int
    queue_place: int | None
    status: SpeakerStatus
    speaking_seconds: int
    created_at: str
    item_title: str
    item_position: int | None
    email: str
    phone: str


class StaffLiveBoardOut(Answer):
    agenda_id: int | None
    live_item_id: int | None
    live_board_active: bool


class MinutesForApprovalOut(Answer):
    ok: bool
    target_agenda_id: int
    target_agenda_title: str
    item_id: int
    item_title: str


class MinutesOfMeetingOut(Answer):
    id: int
    title: str
    meeting_date: str | None


class NextMeetingItemOut(Answer):
    id: int
    title: str
    section: str
    standing: bool


class NextMeetingOut(Answer):
    title: str
    meeting_date: str | None
    meeting_time: str
    items_from: str
    items: list[NextMeetingItemOut]
    minutes: MinutesOfMeetingOut | None


class AgendaCategoryOut(Answer):
    name: str
    warn_on_leave: bool


class BoardEditorOut(Answer):
    """Somebody who manages the agendas of some boards."""

    id: int
    username: str
    name: str
    boards: list[str]


class AgendaPreferencesOut(Answer):
    city_title: str
    alert_enabled: bool
    alert_level: str
    alert_title: str
    alert_message: str
    alert_link_url: str
    alert_link_label: str
    office_address: str
    office_phone: str
    records_law_name: str
    footer_text: str
    footer_important_numbers: str
    city_website_url: str
    city_website_label: str
    theme_primary: str
    theme_secondary: str
    theme_tint: str
    theme_bg: str
    theme_surface: str
    theme_header_bg: str
    theme_footer_bg: str
    directory_url: str
    directory_label: str
    home_heading: str
    home_intro_body: str
    home_blog_enabled: bool
    home_blog_count: int
    home_blog_style: HomeBlogStyle
    home_blog_position: HomeBlogPosition
    home_blog_heading: str
    home_hidden_cards: list[str]
    city_logo_key: str
    has_city_logo: bool
    hero_image_key: str
    has_hero_image: bool
    logo_version: str
    hero_version: str
    city_name: str
    include_item_cover_sheets: bool
    include_page_numbers: bool
    meeting_location: str
    meeting_time: str
    other_notes: str
    footer_disclosures: str
    bodies: list[str]
    proposal_bodies: list[str]
    sections: list[str]
    categories: list[AgendaCategoryOut]
    posting_notice_hours: int
    official_newspaper: str
    hearing_notice_days: int
    ordinance_notice_closing: str
    code_update_days: int


class AgendaTemplateItemOut(Answer):
    title: str
    section: str
    presenter: str
    description: str
    fiscal_impact: str
    recommended_motion: str


class AgendaTemplateOut(Answer):
    id: int
    name: str
    body: str
    meeting_time: str
    items: list[AgendaTemplateItemOut]
    item_count: int
    created_at: str
    updated_at: str


class DocTemplateOut(Answer):
    id: int
    name: str
    doc_kind: TemplateKind
    description: str
    body_template: str
    is_system: bool
    created_at: str
    updated_at: str


class ReadinessProblemOut(Answer):
    text: str
    fix: ReadinessFix
    item_id: int | None


class AgendaReadinessOut(Answer):
    problems: list[ReadinessProblemOut]
    notes: list[str]
    post_by: str | None
    late: bool
    notice_hours: int


class AgendaOut(Answer):
    id: int
    title: str
    body: str
    meeting_date: str | None
    meeting_time: str
    status: str
    finalized_at: str | None
    created_at: str
    updated_at: str
    media_url: str
    media_type: MediaType
    minutes_status: MinutesStatus
    amended_at: str | None
    cancelled_at: str | None
    item_count: int
    doc_count: int
    post_by: str | None = None
    has_transcript: bool = LEFT_OUT
    has_captions: bool = LEFT_OUT
    has_uploaded_packet: bool = LEFT_OUT
    pdf_sizes: dict[str, int] = LEFT_OUT
    upcoming: bool = LEFT_OUT


class CouncilRosterOut(Answer):
    members: list[str]
    seated: bool = LEFT_OUT


class OrdinancePassageOut(Answer):
    item_id: int
    ordinance_number: str
    title: str
    minutes_action: str
    minutes_motion_by: str
    minutes_second_by: str
    minutes_vote: str
    minutes_roll_call: list[RollCallVoteOut]
    motions: list[AgendaMotionOut]
    agenda_id: int | None
    agenda_title: str
    body: str
    meeting_date: str | None


class OrdinanceHistoryOut(Answer):
    items: list[OrdinancePassageOut]


class AgendaAsTemplateOut(Answer):
    id: int
    name: str
    item_count: int


class AgendaDeletedOut(Answer):
    deleted: bool
    id: int
    moved_to_backlog: int
    folder: str


class SubmissionDocumentApprovedOut(Answer):
    status: str
    agenda_doc_id: int
    told: str


class SubmissionDeclinedOut(Answer):
    status: str
    told: str


class SubmissionAcceptedOut(Answer):
    status: str
    agenda_id: int
    item_id: int
    told: str


class PacketUploadedOut(Answer):
    has_uploaded_packet: bool
    uploaded_packet_name: str
    upload_check: UploadCheckOut | None


class UploadedPacketRemovedOut(Answer):
    has_uploaded_packet: bool
    uploaded_packet_name: str


class MinutesUploadedOut(Answer):
    has_uploaded_minutes: bool
    uploaded_minutes_name: str
    upload_check: UploadCheckOut | None


class UploadedMinutesRemovedOut(Answer):
    has_uploaded_minutes: bool
    uploaded_minutes_name: str


class OrdinanceStepOut(Answer):
    label: str
    done_on: str
    due_on: str
    late: bool


class NextNumberOut(Answer):
    number: str


class FollowUpOut(Answer):
    title: str
    assigned_to: str
    target_date: str
    todo_status: TodoStatus


class DecisionOut(Answer):
    """A motion with its result. ``votes`` is "" where the minutes do not say who voted how."""

    agenda_id: int
    item_id: int
    motion_id: int | None
    agenda_title: str
    body: str
    meeting_date: str
    number: str
    title: str
    motion: str
    minutes_action: str
    minutes_motion_by: str
    minutes_second_by: str
    minutes_vote: str
    votes: str
    minutes_approved: bool
    # Of the item, so each of its motions has the same.
    follow_ups: list[FollowUpOut]


class OrdinanceMeetingOut(Answer):
    agenda_id: int
    item_id: int
    agenda_title: str
    body: str
    meeting_date: str
    minutes_action: str
    minutes_vote: str


class OrdinanceOut(Answer):
    """An ordinance the city is working on. A date is "" until it is known."""

    id: int
    number: str
    title: str
    code_section: str
    summary: str
    first_reading_on: str
    hearing_on: str
    hearing_notice_on: str
    hearing_proof_on: str
    adopted_on: str
    publish_as: PublishAs
    summary_approved_on: str
    published_on: str
    publication_proof_on: str
    code_updated_on: str
    effective_on: str
    outcome: OrdinanceOutcome
    notes: str
    steps: list[OrdinanceStepOut]
    # What does not fit together, such as a notice printed too late.
    problems: list[str]
    meetings: list[OrdinanceMeetingOut]


class OrdinanceNoticeOut(Answer):
    text: str


class PastFileGuessOut(Answer):
    """What the name of an old file says. Empty where it does not say."""

    name: str
    meeting_date: str
    body: str
    file_kind: PastFileKind | None
    special: bool
    notes: list[str]
    problem: str


class PastFileGuessesOut(Answer):
    files: list[PastFileGuessOut]


class PastFileImportedOut(Answer):
    agenda_id: int
    agenda_title: str
    added: bool
    notes: list[str]


class PastMeetingWaitingOut(Answer):
    """An imported meeting that is not public yet, with the names of its files."""

    id: int
    title: str
    body: str
    meeting_date: str
    packet: str
    minutes: str
    attachments: int
    minutes_approved: bool
    may_be_closed: bool
    may_list_people: bool
    still_reading: bool


class PastMeetingRefusedOut(Answer):
    id: int
    problem: str


class PastMeetingsPublishedOut(Answer):
    published: int
    refused: list[PastMeetingRefusedOut]


class ItemWithNoteOut(Answer):
    agenda_item_id: int
    section: str
    title: str
    recommended_motion: str
    note: str


class PacketNotesOut(Answer):
    """A meeting with the private notes of the person who asks."""

    agenda_id: int
    title: str
    body: str
    meeting_date: str
    note: str
    items: list[ItemWithNoteOut]


class NoteSavedOut(Answer):
    note: str
