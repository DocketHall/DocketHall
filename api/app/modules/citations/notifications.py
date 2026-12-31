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

"""What citations add to the staff bell."""
from ...registry.notification_items import ActionItem, Bell, snippet, table_exists
from . import queries
from .links import contest_link


def action_items(bell: Bell) -> list[ActionItem]:
    """Contested citations."""
    if bell.is_resident or not table_exists(bell.cur, "municipal_bills"):
        return []
    if not bell.shows("citations_contested", "citations.manage"):
        return []
    return [
        {
            "key": f"citation-contested-{r['id']}",
            "category": "citations",
            "badge": "Citation Contested",
            "severity": "urgent",
            "title": f"{r['reference_number']} · {snippet(r['description'], 50)}" if (r["description"] or "").strip() else r["reference_number"],
            "detail": snippet(r["dispute_notes"]) or "Contested online — hearing/review requested.",
            "route": contest_link(r["id"]),
            "created_at": r["updated_at"].isoformat() if r["updated_at"] else "",
        }
        for r in queries.waiting_for_a_hearing(bell)
    ]
