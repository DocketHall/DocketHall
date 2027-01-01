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

TriageStatus = Literal["active", "archive_candidate", "archived_exempt"]
WebVersionStatus = Literal["draft", "approved", "stale", "archived"]
RemediationStatus = Literal["open", "in_progress", "fulfilled", "declined"]
PublishPolicy = Literal["advisory", "strict"]
GenerationMethod = Literal["ocr_deterministic", "ai_draft", "manual"]
Publication = Literal["alongside", "web_only"]
ExemptionType = Literal["", "archived_web", "preexisting_document"]
