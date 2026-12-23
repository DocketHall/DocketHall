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

"""What the health endpoints answer, for the generated API description.

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from typing import Any

from .answers import Answer


class HealthOut(Answer):
    status: str


class ReadyOut(Answer):
    """``checks`` is only shown to a local probe or someone who manages settings."""

    status: str
    checks: dict[str, Any] | None = None
