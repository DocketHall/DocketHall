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

"""The values that a field can have. The web app's types come from these."""

from typing import Literal

RevisionStatus = Literal["", "revised", "addendum"]
MediaType = Literal["", "video", "audio"]
MinutesStatus = Literal["draft", "approved"]
# Empty for an item that is no task.
TodoStatus = Literal["", "open", "in_progress", "done"]
Recurrence = Literal["none", "monthly", "quarterly", "yearly", "every_agenda", "first_agenda_month"]
SubmissionStatus = Literal["pending", "accepted", "declined"]
DocumentApproval = Literal["pending", "approved", "declined"]
SpeakerStance = Literal["in_favor", "opposed", "neutral"]
SpeakerStatus = Literal["waiting", "speaking", "completed", "skipped", "cancelled"]
AgendaCommentStatus = Literal["approved", "hidden"]
# The PDFs that staff upload in place of those that are made.
UploadedPdfKind = Literal["packet", "minutes"]
TemplateKind = Literal["resolution", "ordinance", "proclamation", "memo"]
# Whether the newspaper prints the whole ordinance or a summary of it.
PublishAs = Literal["full", "summary"]
# Empty while it is under way or once it is adopted.
OrdinanceOutcome = Literal["", "withdrawn", "not_adopted"]
# What a motion needs to pass. Empty for the usual vote: more ayes than nays.
VoteNeeded = Literal["", "two_thirds_voting", "majority_members", "two_thirds_members", "three_fourths_members", "four_fifths_members"]

# No column holds these.
OrdinanceNoticeKind = Literal["hearing", "adoption"]
DocumentType = Literal["PDF", "DOCX", "XLSX", "PPTX", "CSV", "TEXT", "JPG", "PNG"]
ReadinessFix = Literal["date", "item", "recording"]
# What a file from before DocketHall is to its meeting.
PastFileKind = Literal["packet", "minutes", "attachment"]
