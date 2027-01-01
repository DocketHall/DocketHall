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


"""Search the outside websites the city has listed."""

from ..auth.config import is_demo_mode
from ..other_sites.external_search import search_external_websites
from ..registry.tool_call import ToolResult
from .providers import load_external_search_urls


def search_city_websites(args: dict, _user: dict) -> ToolResult:
    if is_demo_mode():
        return {"ok": False, "error": "External website search is disabled in Demo Mode."}, None
    ext_urls = load_external_search_urls()
    if not ext_urls:
        return {"ok": False, "error": "No external websites are configured."}, None
    q = str(args.get("query") or "").strip()
    site_url = str(args.get("site_url") or "").strip()
    return search_external_websites(q, ext_urls, site_url), None
