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

"""Where a complaint or a work order opens. Emails put "/app" before these; Action Items and deadline alerts do not."""


def staff_complaint_link(complaint_id: int) -> str:
    return f"#complaints-manage/{complaint_id}"


def work_order_link(order_id: int) -> str:
    return f"#complaints-manage/work_orders?edit=order-{order_id}"
