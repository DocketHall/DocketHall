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

"""City page tables, and example pages for a demo."""
from .statement import upgrade_generated_statement
from .. import migrations, page_queries as queries
from ..auth.config import is_demo_mode
from ..db import pool
from ..locks import AdvisoryLock

SCHEMA = """
CREATE TABLE IF NOT EXISTS city_pages (
    id         BIGSERIAL PRIMARY KEY,
    slug       TEXT NOT NULL UNIQUE,
    title      TEXT NOT NULL,
    summary    TEXT NOT NULL DEFAULT '',
    body       TEXT NOT NULL DEFAULT '',
    category   TEXT NOT NULL DEFAULT 'City Services',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_public  BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS city_quick_links (
    id          BIGSERIAL PRIMARY KEY,
    label       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

TABLES = """
CREATE TABLE city_pages (
    id         BIGSERIAL PRIMARY KEY,
    slug       TEXT NOT NULL UNIQUE,
    title      TEXT NOT NULL,
    summary    TEXT NOT NULL DEFAULT '',
    body       TEXT NOT NULL DEFAULT '',
    category   TEXT NOT NULL DEFAULT 'City Services',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_public  BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE city_quick_links (
    id          BIGSERIAL PRIMARY KEY,
    label       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

_SEED_PAGES: list[dict] = [
    {
        "slug": "trash-and-recycling",
        "title": "Trash, Recycling & Yard Waste",
        "category": "City Services",
        "summary": "Weekly curbside collection guidelines, holiday schedule shifts, and seasonal brush pickup.",
        "body": (
            "Curbside trash and recycling carts should be placed at the curb by 7:00 AM on your scheduled pickup day.\n\n"
            "• Holiday Delays: When a major holiday falls on or before your collection day, pickup shifts by one day.\n"
            "• Yard Waste & Brush: Place bundled brush or yard waste bags at the street edge during scheduled spring and fall cleanups.\n\n"
            "(Edit this page in Admin → City Pages & Quick Links to add your local hauler phone number and pickup day.)"
        ),
        "sort_order": 1,
    },
    {
        "slug": "utilities-and-billing",
        "title": "Water, Sewer & Utility Billing",
        "category": "Utilities",
        "summary": "How municipal utility bills are issued, payment options, and after-hours water emergency contacts.",
        "body": (
            "Municipal water and sewer bills are issued quarterly/monthly according to your city billing cycle.\n\n"
            "• Payment Options: Pay at City Hall, by mail, or via the online payment link.\n"
            "• Water/Sewer Emergencies: Contact City Hall during business hours or the Public Works emergency line after hours.\n\n"
            "(Edit this page in Admin → City Pages & Quick Links with your city's exact billing schedule and phone numbers.)"
        ),
        "sort_order": 2,
    },
    {
        "slug": "snow-and-parking",
        "title": "Winter Snow Plowing & Parking Policy",
        "category": "Public Works",
        "summary": "Seasonal on-street parking restrictions during snowfalls to keep city streets clear and safe.",
        "body": (
            "To allow snowplows to clear streets safely from curb to curb, no on-street parking is permitted during snow emergencies "
            "or after snowfall of 2 inches or more until streets have been plowed full-width.\n\n"
            "Please do not push or blow snow from driveways back into city streets."
        ),
        "sort_order": 3,
    },
]

_SEED_LINKS: list[dict] = [
    {
        "label": "Apply for a Building or Zoning Permit",
        "description": "Online permit applications, fee schedule, and document uploads.",
        "url": "/permits",
        "sort_order": 1,
    },
    {
        "label": "Reserve City Hall / Community Room",
        "description": "Check facility availability and submit a rental request.",
        "url": "/reserve",
        "sort_order": 2,
    },
]


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.PAGES_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        if is_demo_mode() and queries.count_pages(conn) == 0:
            for page in _SEED_PAGES:
                queries.insert_page_if_new(conn, {**page, "updated_by": "system"})
        upgrade_generated_statement(conn)
        if is_demo_mode() and queries.count_links(conn) == 0:
            for link in _SEED_LINKS:
                queries.insert_link(conn, link)
