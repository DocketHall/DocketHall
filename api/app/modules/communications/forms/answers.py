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

"""What the public form and poll endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ....answers import PublicAnswer


class FormFieldOut(PublicAnswer):
    """One question on a form or poll."""

    key: str | None = None
    section: str | None = None
    label: str | None = None
    type: str | None = None
    required: bool | None = None
    help_text: str | None = None
    options: list[str] | None = None
    rows: list[str] | None = None
    not_before: str | None = None


class PollResultsOut(PublicAnswer):
    total_votes: int
    # Both are keyed by the form's own field keys and choices, which have no fixed names.
    tallies: dict[str, dict[str, int]]
    labels: dict[str, str]


class PublicFormOut(PublicAnswer):
    id: int
    slug: str | None
    title: str | None
    form_kind: str | None
    description: str | None
    fields: list[FormFieldOut]
    allow_anonymous: bool
    show_poll_results: bool
    closes_at: str | None
    is_public: bool
    sort_order: int | None
    created_at: str | None
    updated_at: str | None
    submission_count: int
    poll_results: PollResultsOut | None


class ClosedFormOut(PublicAnswer):
    title: str
    closed_on: str


class FormReceiptOut(PublicAnswer):
    id: int
    form_id: int
    created_at: str | None
    poll_results: PollResultsOut | None
    receipt_held_back: bool = False
