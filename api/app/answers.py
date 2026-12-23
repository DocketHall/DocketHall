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

"""The base of the response models.

A response model describes what an endpoint already answers, for the generated API description. It
lets extra keys through, and its routes set ``response_model_exclude_unset=True``, so it can never
drop a field or add one. Its fields carry no length limits: those guard what callers send, and on an
answer a limit would turn a long stored value into a server error. ``scripts/security_guard.py``
checks only models that subclass ``BaseModel`` in their own file, so it does not ask for them here.
Never use this base for a request body.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Answer(BaseModel):
    model_config = ConfigDict(extra="allow")
