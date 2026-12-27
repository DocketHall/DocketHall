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

"""Where a permit or a contractor opens: for staff, and for the person it belongs to.

Action Items and deadline alerts use these as they are, and emails put "/app" before them.
"""


def staff_permit_link(permit_id: int) -> str:
    return f"#permits-review/{permit_id}"


def own_permit_link(permit_id: int) -> str:
    return f"#my-permits/{permit_id}"


def staff_contractor_link(contractor_id: int) -> str:
    return f"#contractors?edit=contractor-{contractor_id}"
