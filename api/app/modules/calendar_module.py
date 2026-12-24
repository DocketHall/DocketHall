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

"""City Calendar module definition."""
from ..city_calendar import event_routes, event_schema
from ..registry import CivicModule
from . import calendar_parts as parts, calendar_tools

CALENDAR_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "calendar_events",
        ["id", "title", "event_date", "start_time", "end_time", "location", "category", "description", "is_public", "created_by", "created_at"],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="calendar",
    position=70,
    public_cards=("calendar",),
    public_paths={"calendar": "/calendar"},
    name="City Calendar",
    description="Public community calendar of city events and closures, synced with council meetings.",
    routers=[event_routes.router],
    bootstrap=event_schema.bootstrap,
    tables=event_schema.TABLES,
    permissions=[
        {"key": "calendar.manage", "label": "Manage City Calendar, Events & Reservations"},
    ],
    nav_groups=[
        {
            "id": "calendar-staff",
            "label": "City Calendar",
            "section_title": "Staff",
            "permission": "calendar.manage",
            "items": [
                {"section": "calendar-manage/events", "label": "City Events", "permission": "calendar.manage"},
                {"section": "preferences-calendar", "label": "Calendar & Rental Settings", "permission": "calendar.manage"},
            ],
        },
    ],
    backup_tables=CALENDAR_BACKUP_TABLES,
    search=parts.search,
    alert_groups=("calendar",),
    presets={
        "standard": {},
    },
    assistant_tools=calendar_tools.TOOLS,
)
