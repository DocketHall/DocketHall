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
from ...registry.module_parts import Alerts, BackupTable, PublicCard, PublicSite
from ...registry import CivicModule
from ...text.search_words import RECORD
from . import migrations, routes, schema, search, tools
from .gatherings import CITY_GATHERINGS

BACKUP_TABLES: list[BackupTable] = [
    (
        "calendar_events",
        ["id", "title", "event_date", "start_time", "end_time", "location", "category", "description", "is_public", "created_by", "created_at", "series_id"],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="calendar",
    name="City Calendar",
    description="Public community calendar of city events and closures, synced with council meetings.",
    position=70,
    presets={
        "standard": {},
    },
    routers=[routes.router],
    tables=schema.TABLES,
    migrations=migrations.MIGRATIONS,
    backup_tables=BACKUP_TABLES,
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
    rate_limits=[
        # Before the rule it falls under, or it would never count.
        ("GET", "/api/calendar/public/ics", 30, 60),
        ("GET", "/api/calendar/public/feed.ics", 30, 60),
        ("GET", "/api/calendar/public", 60, 60),
        ("GET", "/api/calendar/programs/public", 60, 60),
        ("GET", "/api/calendar/programs/registrations/public-lookup", 60, 60),
        ("POST", "/api/calendar/programs/*/register$", 20, 60),
    ],
    public=PublicSite(cards=(PublicCard("calendar", "/calendar"),), search=search.search, search_tier=RECORD),
    alerts=Alerts(groups=("calendar",)),
    assistant_tools=tools.TOOLS,
    offers=(CITY_GATHERINGS,),
)
