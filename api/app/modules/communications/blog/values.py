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

CommentPolicy = Literal["disabled", "moderated", "open"]
PostCommentPolicy = Literal["inherit", "disabled", "moderated", "open"]
RssPolicy = Literal["always_ask", "include", "exclude"]
CommentStatus = Literal["pending", "approved", "rejected"]

# No column holds these.
PostState = Literal["draft", "scheduled", "published", "expired"]
