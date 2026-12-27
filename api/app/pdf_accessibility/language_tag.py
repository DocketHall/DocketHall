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

"""The language of a document as staff type it. ``pdf/languages.py`` knows which are real."""

from typing import Annotated

from pydantic import AfterValidator, Field

from ..pdf.languages import optional_language

# Such as "en-US". "" is accepted.
LanguageTag = Annotated[str, Field(max_length=24), AfterValidator(optional_language)]
