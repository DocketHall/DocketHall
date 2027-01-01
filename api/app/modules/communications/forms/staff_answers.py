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

from pydantic import JsonValue

from ....answers import LEFT_OUT, Answer
from .answers import FormFieldOut, PollResultsOut
from .values import FormKind, FormSubmissionStatus, ForwardStatus


class StaffFormOut(Answer):
    id: int
    slug: str
    title: str
    form_kind: FormKind
    description: str
    fields: list[FormFieldOut]
    allow_anonymous: bool
    show_poll_results: bool
    closes_at: str | None
    is_public: bool
    sort_order: int
    created_at: str
    updated_at: str
    submission_count: int
    poll_results: PollResultsOut | None
    created_by: str
    forward_emails: str
    is_closed: bool = LEFT_OUT


class FormSubmissionOut(Answer):
    id: int
    form_id: int
    submitter_name: str
    submitter_email: str
    submitter_phone: str
    responses: dict[str, JsonValue]
    status: FormSubmissionStatus
    staff_notes: str
    created_at: str
    forward_status: ForwardStatus


class SavedSubmissionOut(Answer):
    id: int
    status: FormSubmissionStatus
    staff_notes: str
