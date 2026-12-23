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

"""City information pages and quick links."""
from .models import PageIn, PagePatch, QuickLinkIn, QuickLinkPatch
from .routes import router
from .schema import bootstrap
from .statement import accessibility_statement_warnings

__all__ = [
    "PageIn", "PagePatch", "QuickLinkIn", "QuickLinkPatch", "accessibility_statement_warnings", "bootstrap", "router",
]
