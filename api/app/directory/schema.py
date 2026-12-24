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

"""Directory tables, and example entries for a demo."""
from .. import migrations
from ..auth.config import is_demo_mode
from ..db import pool
from ..locks import AdvisoryLock
from ..rows import returned_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS city_directory_entries (
    id           BIGSERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    title_role   TEXT NOT NULL DEFAULT '',
    department   TEXT NOT NULL DEFAULT '',
    email        TEXT NOT NULL DEFAULT '',
    phone        TEXT NOT NULL DEFAULT '',
    office_hours TEXT NOT NULL DEFAULT '',
    notes        TEXT NOT NULL DEFAULT '',
    is_elected   BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    is_public    BOOLEAN NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS city_faqs (
    id         BIGSERIAL PRIMARY KEY,
    question   TEXT NOT NULL,
    answer     TEXT NOT NULL DEFAULT '',
    category   TEXT NOT NULL DEFAULT 'General',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_public  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS city_community_resources (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT 'Local Business',
    description TEXT NOT NULL DEFAULT '',
    address     TEXT NOT NULL DEFAULT '',
    phone       TEXT NOT NULL DEFAULT '',
    email       TEXT NOT NULL DEFAULT '',
    website_url TEXT NOT NULL DEFAULT '',
    hours       TEXT NOT NULL DEFAULT '',
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS city_board_members (
    id          BIGSERIAL PRIMARY KEY,
    board_name  TEXT NOT NULL,
    seat_name   TEXT NOT NULL DEFAULT '',
    member_name TEXT NOT NULL DEFAULT '',
    email       TEXT NOT NULL DEFAULT '',
    term_start  TEXT NOT NULL DEFAULT '',
    term_end    TEXT NOT NULL DEFAULT '',
    is_vacant   BOOLEAN NOT NULL DEFAULT FALSE,
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    notes       TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS city_locations (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    category       TEXT NOT NULL DEFAULT 'Park & Trail',
    description    TEXT NOT NULL DEFAULT '',
    address        TEXT NOT NULL DEFAULT '',
    hours          TEXT NOT NULL DEFAULT '',
    phone          TEXT NOT NULL DEFAULT '',
    email          TEXT NOT NULL DEFAULT '',
    website_url    TEXT NOT NULL DEFAULT '',
    amenities      TEXT NOT NULL DEFAULT '',
    ada_accessible BOOLEAN NOT NULL DEFAULT TRUE,
    latitude       DOUBLE PRECISION,
    longitude      DOUBLE PRECISION,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_public      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

TABLES = """
CREATE TABLE city_directory_entries (
    id           BIGSERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    title_role   TEXT NOT NULL DEFAULT '',
    department   TEXT NOT NULL DEFAULT '',
    email        TEXT NOT NULL DEFAULT '',
    phone        TEXT NOT NULL DEFAULT '',
    office_hours TEXT NOT NULL DEFAULT '',
    notes        TEXT NOT NULL DEFAULT '',
    is_elected   BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    is_public    BOOLEAN NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE city_faqs (
    id         BIGSERIAL PRIMARY KEY,
    question   TEXT NOT NULL,
    answer     TEXT NOT NULL DEFAULT '',
    category   TEXT NOT NULL DEFAULT 'General',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_public  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE city_community_resources (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT 'Local Business',
    description TEXT NOT NULL DEFAULT '',
    address     TEXT NOT NULL DEFAULT '',
    phone       TEXT NOT NULL DEFAULT '',
    email       TEXT NOT NULL DEFAULT '',
    website_url TEXT NOT NULL DEFAULT '',
    hours       TEXT NOT NULL DEFAULT '',
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE city_board_members (
    id          BIGSERIAL PRIMARY KEY,
    board_name  TEXT NOT NULL,
    seat_name   TEXT NOT NULL DEFAULT '',
    member_name TEXT NOT NULL DEFAULT '',
    email       TEXT NOT NULL DEFAULT '',
    term_start  TEXT NOT NULL DEFAULT '',
    term_end    TEXT NOT NULL DEFAULT '',
    is_vacant   BOOLEAN NOT NULL DEFAULT FALSE,
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    notes       TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE city_locations (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    category       TEXT NOT NULL DEFAULT 'Park & Trail',
    description    TEXT NOT NULL DEFAULT '',
    address        TEXT NOT NULL DEFAULT '',
    hours          TEXT NOT NULL DEFAULT '',
    phone          TEXT NOT NULL DEFAULT '',
    email          TEXT NOT NULL DEFAULT '',
    website_url    TEXT NOT NULL DEFAULT '',
    amenities      TEXT NOT NULL DEFAULT '',
    ada_accessible BOOLEAN NOT NULL DEFAULT TRUE,
    latitude       DOUBLE PRECISION,
    longitude      DOUBLE PRECISION,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_public      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

_SEED_RESOURCES = [
    (
        "Lakeview Hardware & Supply",
        "Local Business",
        "Full-service neighborhood hardware store, lumber, seasonal lawn & garden supplies, and tool rentals.",
        "214 Main Street",
        "(555) 234-1120",
        "info@lakeviewhardware.example",
        "https://example.com/lakeview-hardware",
        "Mon–Sat 7:30am–6pm, Sun 9am–4pm",
        True,
        1,
    ),
    (
        "Lakeside Food Shelf & Community Pantry",
        "Nonprofit & Civic",
        "Free weekly groceries, senior meal delivery coordination, and emergency household assistance for residents.",
        "408 Oak Avenue",
        "(555) 234-4490",
        "pantry@lakesidecares.example",
        "https://example.com/lakeside-pantry",
        "Tue & Thu 10am–6pm, Sat 9am–1pm",
        True,
        2,
    ),
    (
        "Regional Water & Electric Utility",
        "Utilities & Emergency",
        "24/7 outage reporting, utility locates, and residential service connections.",
        "890 Industrial Parkway",
        "(555) 234-9000",
        "support@regionalutility.example",
        "https://example.com/regional-utility",
        "24/7 Emergency Dispatch",
        False,
        3,
    ),
    (
        "Lakeside Public Library",
        "Schools & Youth",
        "Public computers, Wi-Fi hotspots, children's storytime, and community meeting rooms.",
        "105 Civic Plaza",
        "(555) 234-7750",
        "library@lakesidelibrary.example",
        "https://example.com/lakeside-library",
        "Mon–Thu 9am–8pm, Fri–Sat 9am–5pm",
        False,
        4,
    ),
]


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.DIRECTORY_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM city_community_resources"))[0] == 0:
            for item in _SEED_RESOURCES:
                conn.execute(
                    "INSERT INTO city_community_resources "
                    "(name, category, description, address, phone, email, website_url, hours, is_featured, sort_order, is_public) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)",
                    item,
                )
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM city_board_members"))[0] == 0:
            for b_row in (
                ("Planning Commission", "Chair — Seat 1", "Elena Rostova", "planning1@city.example", "2024-01-01", "2027-12-31", False, 1, "3-year term"),
                ("Planning Commission", "Commissioner — Seat 2", "David Kim", "planning2@city.example", "2025-01-01", "2028-12-31", False, 2, "3-year term"),
                ("Park & Recreation Board", "Member — Seat 3 (Open)", "", "", "", "", True, 3, "Accepting resident applications"),
            ):
                conn.execute(
                    "INSERT INTO city_board_members "
                    "(board_name, seat_name, member_name, email, term_start, term_end, is_vacant, sort_order, notes, is_public) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)",
                    b_row,
                )
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM city_locations"))[0] == 0:
            for loc_row in (
                ("City Hall", "City Facility", "Municipal administrative offices, City Clerk counter, and Council Chambers.", "100 Main Street", "Mon–Fri 8:00am–4:30pm", "(555) 234-1000", "clerk@city.example", "", "Council Chambers, Permit Counter, Public Wi-Fi, ADA Parking", True, 1),
                ("Lakeside Park & Trailhead", "Park & Trail", "Waterfront park with paved multi-use trail, picnic pavilion, and public boat launch.", "450 Lakeshore Drive", "Daily 6:00am–10:00pm", "(555) 234-1050", "", "", "Playground, Picnic Pavilion, Boat Launch, Restrooms, Paved ADA Trail", True, 2),
                ("Municipal Recycling & Yard Waste Drop-off", "Utility & Drop-off", "Residential brush, leaves, and single-stream recycling drop-off site.", "920 Public Works Way", "Wed 12pm–6pm, Sat 8am–2pm", "(555) 234-1080", "", "", "Yard Waste, Electronics Recycling, Cardboard", True, 3),
            ):
                conn.execute(
                    "INSERT INTO city_locations "
                    "(name, category, description, address, hours, phone, email, website_url, amenities, ada_accessible, sort_order, is_public) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)",
                    loc_row,
                )
