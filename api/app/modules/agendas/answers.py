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

"""What the public agenda endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from datetime import date

from ...answers import PublicAnswer


class PublicAgendaSummaryOut(PublicAnswer):
    id: int
    title: str
    body: str
    meeting_date: str | None
    meeting_time: str
    status: str
    finalized_at: str | None
    created_at: str | None
    updated_at: str | None
    media_url: str
    media_type: str
    minutes_status: str
    amended_at: str | None
    cancelled_at: str | None
    item_count: int
    doc_count: int
    has_transcript: bool
    has_captions: bool
    has_uploaded_packet: bool = False
    # Bytes of "summary", "packet" and "minutes", for those that are known.
    pdf_sizes: dict[str, int]
    # The meeting is today or later by the city's clock.
    upcoming: bool


class PublicAgendaListOut(PublicAnswer):
    items: list[PublicAgendaSummaryOut]


class PublicAgendaItemOut(PublicAnswer):
    id: int
    position: int
    title: str
    description: str
    section: str
    presenter: str
    recommended_motion: str
    video_timestamp: str


class PublicAgendaCommentOut(PublicAnswer):
    id: int
    agenda_item_id: int | None
    item_position: int | None
    item_title: str
    author_name: str
    body: str
    created_at: str | None


class PublicAgendaOut(PublicAnswer):
    id: int
    title: str
    body: str
    meeting_date: str | None
    meeting_time: str
    media_url: str
    media_type: str
    media_transcript: str
    has_transcript: bool
    has_captions: bool
    has_uploaded_packet: bool = False
    minutes_status: str
    items: list[PublicAgendaItemOut]
    public_comments: list[PublicAgendaCommentOut]
    comments_open: bool
    speakers_open: bool
    cancelled: bool
    meeting_location: str
    live_board_open: bool


class SubmittedCommentOut(PublicAnswer):
    id: int
    agenda_item_id: int | None
    item_title: str
    author_name: str
    body: str
    created_at: str | None
    status: str


class PublicSpeakerOut(PublicAnswer):
    """A speaker as the public sees one: no email, phone or note. The organization is empty until the clerk calls them up."""

    id: int
    agenda_id: int
    agenda_item_id: int | None
    speaker_name: str
    organization: str
    stance: str
    queue_order: int
    queue_place: int | None
    status: str
    speaking_seconds: int
    created_at: str | None
    item_title: str
    item_position: int | None
    # Only in the answer to the person who has just signed up: it takes the sign-up back.
    cancel_token: str | None = None
    receipt_held_back: bool = False


class VoteTallyOut(PublicAnswer):
    aye: int
    nay: int
    abstain: int


class RollCallVoteOut(PublicAnswer):
    member: str | None = None
    vote: str | None = None


class LiveBoardItemOut(PublicAnswer):
    id: int
    position: int
    title: str
    section: str
    recommended_motion: str
    minutes_action: str
    minutes_motion_by: str
    minutes_second_by: str
    minutes_vote: str
    minutes_roll_call: list[RollCallVoteOut]
    tally: VoteTallyOut


class LiveBoardItemSummaryOut(PublicAnswer):
    id: int
    position: int
    title: str
    minutes_action: str
    minutes_vote: str


class LiveBoardOut(PublicAnswer):
    agenda_id: int
    agenda_title: str
    # A date, or "" when the meeting has none.
    meeting_date: date | str
    meeting_time: str
    live_board_active: bool
    live_item_id: int | None
    active_item: LiveBoardItemOut | None
    active_speaker: PublicSpeakerOut | None
    waiting_speakers: list[PublicSpeakerOut]
    items_summary: list[LiveBoardItemSummaryOut]
