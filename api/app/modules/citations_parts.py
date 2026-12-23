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
from ..notification_items import Bell, table_exists
from ..payments.notifications import contested_citation_items


def action_items(bell: Bell) -> list[dict]:
    """Contested citations."""
    if bell.is_resident or not table_exists(bell.cur, "municipal_bills"):
        return []
    return contested_citation_items(bell.cur) if bell.shows("citations_contested", "citations.manage") else []
