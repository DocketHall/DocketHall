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

"""Action items about complaints and work orders for the notification bell."""
from __future__ import annotations

from ...auth.roles import has_permission
from ...registry.notification_items import ActionItem, Bell, snippet
from .links import staff_complaint_link, work_order_link


def complaint_items(bell: Bell) -> list[ActionItem]:
    """New complaints."""
    can_view_private_complaints = has_permission(bell.user, "complaints.view_private")
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT id, complaint_number, subject_property_address, conduct_description,
               complainant_name, is_anonymous, created_at
        FROM complaints
        WHERE status = 'submitted'
        ORDER BY id DESC
        """
    )
    for row in rows:
        cid = row["id"]
        cnum = row["complaint_number"]
        addr = row["subject_property_address"]
        desc = row["conduct_description"]
        cname = row["complainant_name"]
        is_anon = row["is_anonymous"]
        created_at = row["created_at"]
        title = f"{cnum} · {addr}" if (addr or "").strip() else f"Complaint {cnum}"
        who = ((cname or "").strip() or "a resident") if (can_view_private_complaints and not is_anon) else "a resident"
        items.append({
            "key": f"complaint-{cid}",
            "category": "complaints",
            "badge": "New Complaint",
            "severity": "standard",
            "title": title,
            "detail": f"Filed by {who}: {snippet(desc)}",
            "route": staff_complaint_link(cid),
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def work_order_items(bell: Bell) -> list[ActionItem]:
    """Open work orders."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT id, work_order_number, category, location, description, priority, created_at
        FROM public_works_orders
        WHERE status = 'open'
        ORDER BY id DESC
        """
    )
    for row in rows:
        woid = row["id"]
        wonum = row["work_order_number"]
        cat = row["category"]
        loc = row["location"]
        desc = row["description"]
        prio = row["priority"]
        created_at = row["created_at"]
        title = f"{wonum} · {cat}" + (f" ({loc})" if (loc or "").strip() else "")
        items.append({
            "key": f"work-order-{woid}",
            "category": "complaints",
            "badge": "311 / Work Order",
            "severity": "urgent" if prio in ("urgent", "high", "emergency") else "standard",
            "title": title,
            "detail": snippet(desc),
            "route": work_order_link(woid),
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
