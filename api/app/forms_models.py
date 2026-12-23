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

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from typing import Any

from .answers import Answer


class PollResultsOut(Answer):
    total_votes: int
    tallies: dict[Any, Any]
    labels: dict[Any, Any]


class PublicFormOut(Answer):
    id: int
    slug: str | None
    title: str | None
    form_kind: str | None
    description: str | None
    fields: list[Any]
    allow_anonymous: bool
    show_poll_results: bool
    closes_at: str | None
    is_public: bool
    sort_order: int | None
    created_at: str | None
    updated_at: str | None
    submission_count: int
    poll_results: PollResultsOut | None


class FormReceiptOut(Answer):
    id: int
    form_id: int
    created_at: str | None
    poll_results: PollResultsOut | None
