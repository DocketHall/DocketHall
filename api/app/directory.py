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

"""Staff & Council Directory, Local Business / Community Resources, and Self-Service FAQs module."""
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql
from pydantic import BaseModel, Field, field_validator

from .audit import record_audit
from .auth.config import is_demo_mode, require_not_demo_mode
from .auth.sessions import require_permission
from .blog_utils import validate_email_field
from .db import pool
from .registry import is_feature_enabled, require_public_card_enabled
from .locks import AdvisoryLock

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
        conn.execute(SCHEMA)
        if is_demo_mode() and conn.execute("SELECT COUNT(*) FROM city_community_resources").fetchone()[0] == 0:
            for item in _SEED_RESOURCES:
                conn.execute(
                    "INSERT INTO city_community_resources "
                    "(name, category, description, address, phone, email, website_url, hours, is_featured, sort_order, is_public) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)",
                    item,
                )
        if is_demo_mode() and conn.execute("SELECT COUNT(*) FROM city_board_members").fetchone()[0] == 0:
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
        if is_demo_mode() and conn.execute("SELECT COUNT(*) FROM city_locations").fetchone()[0] == 0:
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


router = APIRouter(prefix="/api/directory", tags=["directory"])


def _required_text(value: str | None, detail: str) -> str | None:
    """Strip a name sent in an update; None means it was not sent and stays as it is."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        raise HTTPException(status_code=400, detail=detail)
    return text


class ContactIn(BaseModel):
    name: str = Field(..., max_length=160)
    title_role: str = Field("", max_length=160)
    department: str = Field("", max_length=160)
    email: str = Field("", max_length=254)
    phone: str = Field("", max_length=64)
    office_hours: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)
    is_elected: bool = False
    sort_order: int = 0
    is_public: bool = True

    _check_email = field_validator("email")(validate_email_field)


class ContactPatch(BaseModel):
    name: str | None = Field(None, max_length=160)
    title_role: str | None = Field(None, max_length=160)
    department: str | None = Field(None, max_length=160)
    email: str | None = Field(None, max_length=254)
    phone: str | None = Field(None, max_length=64)
    office_hours: str | None = Field(None, max_length=200)
    notes: str | None = Field(None, max_length=2000)
    is_elected: bool | None = None
    sort_order: int | None = None
    is_public: bool | None = None

    _check_email = field_validator("email")(validate_email_field)


class FaqIn(BaseModel):
    question: str = Field(..., max_length=500)
    answer: str = Field("", max_length=10000)
    category: str = Field("General", max_length=100)
    sort_order: int = 0
    is_public: bool = True


class FaqPatch(BaseModel):
    question: str | None = Field(None, max_length=500)
    answer: str | None = Field(None, max_length=10000)
    category: str | None = Field(None, max_length=100)
    sort_order: int | None = None
    is_public: bool | None = None


class ResourceIn(BaseModel):
    name: str = Field(..., max_length=200)
    category: str = Field("Local Business", max_length=100)
    description: str = Field("", max_length=5000)
    address: str = Field("", max_length=300)
    phone: str = Field("", max_length=64)
    email: str = Field("", max_length=254)
    website_url: str = Field("", max_length=2048)
    hours: str = Field("", max_length=300)
    is_featured: bool = False
    sort_order: int = 0
    is_public: bool = True

    _check_email = field_validator("email")(validate_email_field)


class ResourcePatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    address: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=64)
    email: str | None = Field(None, max_length=254)
    website_url: str | None = Field(None, max_length=2048)
    hours: str | None = Field(None, max_length=300)
    is_featured: bool | None = None
    sort_order: int | None = None
    is_public: bool | None = None

    _check_email = field_validator("email")(validate_email_field)


def _clean_optional_url(raw: str) -> str:
    raw_str = raw or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Website URL contains invalid characters")
    val = raw_str.strip()
    if not val:
        return ""
    if len(val) > 2048 or any(c.isspace() for c in val):
        raise HTTPException(status_code=400, detail="Website URL is invalid or exceeds 2048 characters")
    parsed = urlparse(val)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Website URL must be a valid http:// or https:// URL")
    return val


def _row_to_contact(r) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "title_role": r["title_role"],
        "department": r["department"],
        "email": r["email"],
        "phone": r["phone"],
        "office_hours": r["office_hours"],
        "notes": r["notes"],
        "is_elected": bool(r["is_elected"]),
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


def _row_to_faq(r) -> dict:
    return {
        "id": r["id"],
        "question": r["question"],
        "answer": r["answer"],
        "category": r["category"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def _row_to_resource(r) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "category": r["category"],
        "description": r["description"],
        "address": r["address"],
        "phone": r["phone"],
        "email": r["email"],
        "website_url": r["website_url"],
        "hours": r["hours"],
        "is_featured": bool(r["is_featured"]),
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def _row_to_board(r) -> dict:
    return {
        "id": r["id"],
        "board_name": r["board_name"],
        "seat_name": r["seat_name"],
        "member_name": r["member_name"],
        "email": r["email"],
        "term_start": r["term_start"],
        "term_end": r["term_end"],
        "is_vacant": bool(r["is_vacant"]),
        "is_public": bool(r["is_public"]),
        "sort_order": r["sort_order"],
        "notes": r["notes"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


class BoardMemberIn(BaseModel):
    board_name: str = Field(..., max_length=160)
    seat_name: str = Field("", max_length=160)
    member_name: str = Field("", max_length=160)
    email: str = Field("", max_length=254)
    term_start: str = Field("", max_length=32)
    term_end: str = Field("", max_length=32)
    is_vacant: bool = False
    is_public: bool = True
    sort_order: int = 0
    notes: str = Field("", max_length=2000)

    _check_email = field_validator("email")(validate_email_field)


class BoardMemberPatch(BaseModel):
    board_name: str | None = Field(None, max_length=160)
    seat_name: str | None = Field(None, max_length=160)
    member_name: str | None = Field(None, max_length=160)
    email: str | None = Field(None, max_length=254)
    term_start: str | None = Field(None, max_length=32)
    term_end: str | None = Field(None, max_length=32)
    is_vacant: bool | None = None
    is_public: bool | None = None
    sort_order: int | None = None
    notes: str | None = Field(None, max_length=2000)

    _check_email = field_validator("email")(validate_email_field)


def _row_to_location(r) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "category": r["category"],
        "description": r["description"],
        "address": r["address"],
        "hours": r["hours"],
        "phone": r["phone"],
        "email": r["email"],
        "website_url": r["website_url"],
        "amenities": r["amenities"],
        "ada_accessible": bool(r["ada_accessible"]),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


class LocationIn(BaseModel):
    name: str = Field(..., max_length=200)
    category: str = Field("Park & Trail", max_length=100)
    description: str = Field("", max_length=5000)
    address: str = Field("", max_length=300)
    hours: str = Field("", max_length=300)
    phone: str = Field("", max_length=64)
    email: str = Field("", max_length=254)
    website_url: str = Field("", max_length=2048)
    amenities: str = Field("", max_length=2000)
    ada_accessible: bool = True
    latitude: float | None = Field(None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(None, ge=-180.0, le=180.0, allow_inf_nan=False)
    sort_order: int = 0
    is_public: bool = True

    _check_email = field_validator("email")(validate_email_field)


class LocationPatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    address: str | None = Field(None, max_length=300)
    hours: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=64)
    email: str | None = Field(None, max_length=254)
    website_url: str | None = Field(None, max_length=2048)
    amenities: str | None = Field(None, max_length=2000)
    ada_accessible: bool | None = None
    latitude: float | None = Field(None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(None, ge=-180.0, le=180.0, allow_inf_nan=False)
    sort_order: int | None = None
    is_public: bool | None = None

    _check_email = field_validator("email")(validate_email_field)


@router.get("/public", dependencies=[Depends(require_public_card_enabled("directory"))])
def get_public_directory(q: str = Query("", max_length=200), resource_category: str = Query("", max_length=100)):
    ql = f"%{q.strip()}%"
    rc_filter = resource_category.strip()
    with pool.connection() as conn:
        if q.strip():
            c_rows = conn.execute(
                "SELECT id, name, title_role, department, email, phone, office_hours, notes, "
                "       is_elected, sort_order, is_public, created_at "
                "FROM city_directory_entries "
                "WHERE is_public = TRUE AND (name ILIKE %s OR title_role ILIKE %s OR department ILIKE %s OR email ILIKE %s) "
                "ORDER BY is_elected DESC, sort_order ASC, name ASC LIMIT 200",
                (ql, ql, ql, ql),
            ).fetchall()
            f_rows = conn.execute(
                "SELECT id, question, answer, category, sort_order, is_public, created_at, updated_at "
                "FROM city_faqs "
                "WHERE is_public = TRUE AND (question ILIKE %s OR answer ILIKE %s OR category ILIKE %s) "
                "ORDER BY category ASC, sort_order ASC, id ASC LIMIT 200",
                (ql, ql, ql),
            ).fetchall()
            r_rows = conn.execute(
                "SELECT id, name, category, description, address, phone, email, website_url, hours, "
                "       is_featured, sort_order, is_public, created_at, updated_at "
                "FROM city_community_resources "
                "WHERE is_public = TRUE AND (%s = '' OR category = %s) "
                "AND (name ILIKE %s OR category ILIKE %s OR description ILIKE %s OR address ILIKE %s) "
                "ORDER BY is_featured DESC, sort_order ASC, name ASC LIMIT 200",
                (rc_filter, rc_filter, ql, ql, ql, ql),
            ).fetchall()
            b_rows = conn.execute(
                "SELECT id, board_name, seat_name, member_name, email, term_start, term_end, "
                "       is_vacant, is_public, sort_order, notes, created_at "
                "FROM city_board_members "
                "WHERE is_public = TRUE AND (board_name ILIKE %s OR seat_name ILIKE %s OR member_name ILIKE %s) "
                "ORDER BY board_name ASC, sort_order ASC, id ASC LIMIT 200",
                (ql, ql, ql),
            ).fetchall()
            l_rows = conn.execute(
                "SELECT id, name, category, description, address, hours, phone, email, website_url, "
                "       amenities, ada_accessible, latitude, longitude, sort_order, is_public, created_at, updated_at "
                "FROM city_locations "
                "WHERE is_public = TRUE AND (name ILIKE %s OR category ILIKE %s OR description ILIKE %s OR address ILIKE %s OR amenities ILIKE %s) "
                "ORDER BY sort_order ASC, name ASC LIMIT 200",
                (ql, ql, ql, ql, ql),
            ).fetchall()
        else:
            c_rows = conn.execute(
                "SELECT id, name, title_role, department, email, phone, office_hours, notes, "
                "       is_elected, sort_order, is_public, created_at "
                "FROM city_directory_entries WHERE is_public = TRUE "
                "ORDER BY is_elected DESC, sort_order ASC, name ASC LIMIT 200"
            ).fetchall()
            f_rows = conn.execute(
                "SELECT id, question, answer, category, sort_order, is_public, created_at, updated_at "
                "FROM city_faqs WHERE is_public = TRUE "
                "ORDER BY category ASC, sort_order ASC, id ASC LIMIT 200"
            ).fetchall()
            r_rows = conn.execute(
                "SELECT id, name, category, description, address, phone, email, website_url, hours, "
                "       is_featured, sort_order, is_public, created_at, updated_at "
                "FROM city_community_resources "
                "WHERE is_public = TRUE AND (%s = '' OR category = %s) "
                "ORDER BY is_featured DESC, sort_order ASC, name ASC LIMIT 200",
                (rc_filter, rc_filter),
            ).fetchall()
            b_rows = conn.execute(
                "SELECT id, board_name, seat_name, member_name, email, term_start, term_end, "
                "       is_vacant, is_public, sort_order, notes, created_at "
                "FROM city_board_members WHERE is_public = TRUE "
                "ORDER BY board_name ASC, sort_order ASC, id ASC LIMIT 200"
            ).fetchall()
            l_rows = conn.execute(
                "SELECT id, name, category, description, address, hours, phone, email, website_url, "
                "       amenities, ada_accessible, latitude, longitude, sort_order, is_public, created_at, updated_at "
                "FROM city_locations WHERE is_public = TRUE "
                "ORDER BY sort_order ASC, name ASC LIMIT 200"
            ).fetchall()
    return {
        "contacts": [_row_to_contact(r) for r in c_rows],
        "faqs": [_row_to_faq(r) for r in f_rows],
        "resources": [_row_to_resource(r) for r in r_rows] if is_feature_enabled("communications", "resources") else [],
        "boards": [_row_to_board(r) for r in b_rows],
        "locations": [_row_to_location(r) for r in l_rows],
    }


@router.get("/contacts")
def list_contacts(_: dict = Depends(require_permission("directory.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, title_role, department, email, phone, office_hours, notes, "
            "       is_elected, sort_order, is_public, created_at "
            "FROM city_directory_entries ORDER BY is_elected DESC, sort_order ASC, name ASC"
        ).fetchall()
    return [_row_to_contact(r) for r in rows]


def _insert(conn, table: str, values: dict, returning: str):
    """Columns left out of ``values`` take the table's default."""
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(sql.Placeholder() * len(values)),
        sql.SQL(returning),
    )
    return conn.execute(query, tuple(values.values())).fetchone()


def insert_contact(conn, values: dict):
    """Add a directory entry for the screen or the assistant, which check permission and input first."""
    return _insert(
        conn, "city_directory_entries", values,
        "id, name, title_role, department, email, phone, office_hours, notes, is_elected, sort_order, is_public, created_at",
    )


def insert_faq(conn, values: dict):
    """Add a FAQ for the screen or the assistant, which check permission and input first."""
    return _insert(
        conn, "city_faqs", values, "id, question, answer, category, sort_order, is_public, created_at, updated_at"
    )


@router.post("/contacts", status_code=201)
def create_contact(body: ContactIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating directory contacts")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    with pool.connection() as conn:
        row = insert_contact(conn, {
            "name": name,
            "title_role": body.title_role.strip(),
            "department": body.department.strip(),
            "email": body.email.strip(),
            "phone": body.phone.strip(),
            "office_hours": body.office_hours.strip(),
            "notes": body.notes.strip(),
            "is_elected": body.is_elected,
            "sort_order": body.sort_order,
            "is_public": body.is_public,
        })
    record_audit(user["username"], "directory.contact_create", "directory_contact", row[0], name)
    return _row_to_contact(row)


@router.patch("/contacts/{contact_id}")
def update_contact(contact_id: int, body: ContactPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating directory contacts")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE city_directory_entries SET "
            "name = COALESCE(%s, name), "
            "title_role = COALESCE(%s, title_role), "
            "department = COALESCE(%s, department), "
            "email = COALESCE(%s, email), "
            "phone = COALESCE(%s, phone), "
            "office_hours = COALESCE(%s, office_hours), "
            "notes = COALESCE(%s, notes), "
            "is_elected = COALESCE(%s, is_elected), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_public = COALESCE(%s, is_public) "
            "WHERE id = %s "
            "RETURNING id, name, title_role, department, email, phone, office_hours, notes, is_elected, sort_order, is_public, created_at",
            (
                _required_text(body.name, "Name is required"),
                body.title_role.strip() if body.title_role is not None else None,
                body.department.strip() if body.department is not None else None,
                body.email.strip() if body.email is not None else None,
                body.phone.strip() if body.phone is not None else None,
                body.office_hours.strip() if body.office_hours is not None else None,
                body.notes.strip() if body.notes is not None else None,
                body.is_elected,
                body.sort_order,
                body.is_public,
                contact_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Directory contact not found")
    record_audit(user["username"], "directory.contact_update", "directory_contact", contact_id, f"Updated contact #{contact_id}")
    return _row_to_contact(row)


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting directory contacts")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_directory_entries WHERE id = %s RETURNING id, name", (contact_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Directory contact not found")
    record_audit(user["username"], "directory.contact_delete", "directory_contact", contact_id, f"Deleted contact #{contact_id}: {row['name']}")
    return {"deleted": True, "id": contact_id}


@router.get("/faqs")
def list_faqs(_: dict = Depends(require_permission("directory.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, question, answer, category, sort_order, is_public, created_at, updated_at "
            "FROM city_faqs ORDER BY category ASC, sort_order ASC, id ASC"
        ).fetchall()
    return [_row_to_faq(r) for r in rows]


@router.post("/faqs", status_code=201)
def create_faq(body: FaqIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating FAQs")
    q_text = body.question.strip()
    if not q_text:
        raise HTTPException(status_code=400, detail="Question is required")
    with pool.connection() as conn:
        row = insert_faq(conn, {
            "question": q_text,
            "answer": body.answer.strip(),
            "category": body.category.strip() or "General",
            "sort_order": body.sort_order,
            "is_public": body.is_public,
        })
    record_audit(user["username"], "directory.faq_create", "directory_faq", row[0], q_text[:80])
    return _row_to_faq(row)


@router.patch("/faqs/{faq_id}")
def update_faq(faq_id: int, body: FaqPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating FAQs")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE city_faqs SET "
            "question = COALESCE(%s, question), "
            "answer = COALESCE(%s, answer), "
            "category = COALESCE(%s, category), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_public = COALESCE(%s, is_public), "
            "updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, question, answer, category, sort_order, is_public, created_at, updated_at",
            (
                _required_text(body.question, "Question is required"),
                body.answer.strip() if body.answer is not None else None,
                body.category.strip() if body.category is not None else None,
                body.sort_order,
                body.is_public,
                faq_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="FAQ not found")
    record_audit(user["username"], "directory.faq_update", "directory_faq", faq_id, f"Updated FAQ #{faq_id}")
    return _row_to_faq(row)


@router.delete("/faqs/{faq_id}")
def delete_faq(faq_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting FAQs")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_faqs WHERE id = %s RETURNING id", (faq_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="FAQ not found")
    record_audit(user["username"], "directory.faq_delete", "directory_faq", faq_id, f"Deleted FAQ #{faq_id}")
    return {"deleted": True, "id": faq_id}


@router.get("/resources")
def list_resources(_: dict = Depends(require_permission("directory.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, category, description, address, phone, email, website_url, hours, "
            "       is_featured, sort_order, is_public, created_at, updated_at "
            "FROM city_community_resources "
            "ORDER BY is_featured DESC, sort_order ASC, name ASC"
        ).fetchall()
    return [_row_to_resource(r) for r in rows]


@router.post("/resources", status_code=201)
def create_resource(body: ResourceIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating community resources")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Resource name is required")
    website_url = _clean_optional_url(body.website_url)
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO city_community_resources "
            "(name, category, description, address, phone, email, website_url, hours, is_featured, sort_order, is_public) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, name, category, description, address, phone, email, website_url, hours, "
            "          is_featured, sort_order, is_public, created_at, updated_at",
            (
                name,
                body.category.strip() or "Local Business",
                body.description.strip(),
                body.address.strip(),
                body.phone.strip(),
                body.email.strip(),
                website_url,
                body.hours.strip(),
                body.is_featured,
                body.sort_order,
                body.is_public,
            ),
        ).fetchone()
    record_audit(user["username"], "directory.resource_create", "directory_resource", row["id"], name)
    return _row_to_resource(row)


@router.patch("/resources/{resource_id}")
def update_resource(resource_id: int, body: ResourcePatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating community resources")
    website_url = _clean_optional_url(body.website_url) if body.website_url is not None else None
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE city_community_resources SET "
            "name = COALESCE(%s, name), "
            "category = COALESCE(%s, category), "
            "description = COALESCE(%s, description), "
            "address = COALESCE(%s, address), "
            "phone = COALESCE(%s, phone), "
            "email = COALESCE(%s, email), "
            "website_url = COALESCE(%s, website_url), "
            "hours = COALESCE(%s, hours), "
            "is_featured = COALESCE(%s, is_featured), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_public = COALESCE(%s, is_public), "
            "updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, name, category, description, address, phone, email, website_url, hours, "
            "          is_featured, sort_order, is_public, created_at, updated_at",
            (
                _required_text(body.name, "Resource name is required"),
                body.category.strip() if body.category is not None else None,
                body.description.strip() if body.description is not None else None,
                body.address.strip() if body.address is not None else None,
                body.phone.strip() if body.phone is not None else None,
                body.email.strip() if body.email is not None else None,
                website_url,
                body.hours.strip() if body.hours is not None else None,
                body.is_featured,
                body.sort_order,
                body.is_public,
                resource_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Community resource not found")
    record_audit(user["username"], "directory.resource_update", "directory_resource", resource_id, f"Updated resource #{resource_id}")
    return _row_to_resource(row)


@router.delete("/resources/{resource_id}")
def delete_resource(resource_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting community resources")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_community_resources WHERE id = %s RETURNING id, name", (resource_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Community resource not found")
    record_audit(user["username"], "directory.resource_delete", "directory_resource", resource_id, f"Deleted resource #{resource_id}: {row['name']}")
    return {"deleted": True, "id": resource_id}


@router.get("/boards")
def list_boards(_: dict = Depends(require_permission("directory.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, board_name, seat_name, member_name, email, term_start, term_end, "
            "       is_vacant, is_public, sort_order, notes, created_at "
            "FROM city_board_members ORDER BY board_name ASC, sort_order ASC, id ASC"
        ).fetchall()
    return [_row_to_board(r) for r in rows]


@router.post("/boards", status_code=201)
def create_board_member(body: BoardMemberIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating board members")
    bname = body.board_name.strip()
    if not bname:
        raise HTTPException(status_code=400, detail="Board / Commission name is required")
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO city_board_members "
            "(board_name, seat_name, member_name, email, term_start, term_end, is_vacant, is_public, sort_order, notes) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, board_name, seat_name, member_name, email, term_start, term_end, is_vacant, is_public, sort_order, notes, created_at",
            (
                bname,
                body.seat_name.strip(),
                body.member_name.strip(),
                body.email.strip(),
                body.term_start.strip(),
                body.term_end.strip(),
                body.is_vacant,
                body.is_public,
                body.sort_order,
                body.notes.strip(),
            ),
        ).fetchone()
    record_audit(user["username"], "directory.board_create", "directory_board", row["id"], f"{bname}: {body.seat_name.strip() or body.member_name.strip()}")
    return _row_to_board(row)


@router.patch("/boards/{board_id}")
def update_board_member(board_id: int, body: BoardMemberPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating board members")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE city_board_members SET "
            "board_name = COALESCE(%s, board_name), "
            "seat_name = COALESCE(%s, seat_name), "
            "member_name = COALESCE(%s, member_name), "
            "email = COALESCE(%s, email), "
            "term_start = COALESCE(%s, term_start), "
            "term_end = COALESCE(%s, term_end), "
            "is_vacant = COALESCE(%s, is_vacant), "
            "is_public = COALESCE(%s, is_public), "
            "sort_order = COALESCE(%s, sort_order), "
            "notes = COALESCE(%s, notes) "
            "WHERE id = %s "
            "RETURNING id, board_name, seat_name, member_name, email, term_start, term_end, is_vacant, is_public, sort_order, notes, created_at",
            (
                _required_text(body.board_name, "Board / Commission name is required"),
                body.seat_name.strip() if body.seat_name is not None else None,
                body.member_name.strip() if body.member_name is not None else None,
                body.email.strip() if body.email is not None else None,
                body.term_start.strip() if body.term_start is not None else None,
                body.term_end.strip() if body.term_end is not None else None,
                body.is_vacant,
                body.is_public,
                body.sort_order,
                body.notes.strip() if body.notes is not None else None,
                board_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Board member not found")
    record_audit(user["username"], "directory.board_update", "directory_board", board_id, f"Updated board seat #{board_id}")
    return _row_to_board(row)


@router.delete("/boards/{board_id}")
def delete_board_member(board_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting board members")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_board_members WHERE id = %s RETURNING id", (board_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Board member not found")
    record_audit(user["username"], "directory.board_delete", "directory_board", board_id, f"Deleted board seat #{board_id}")
    return {"deleted": True, "id": board_id}


_LOC_COLS = (
    "id, name, category, description, address, hours, phone, email, website_url, "
    "amenities, ada_accessible, latitude, longitude, sort_order, is_public, created_at, updated_at"
)


@router.get("/locations")
def list_locations(_: dict = Depends(require_permission("directory.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM city_locations ORDER BY sort_order ASC, name ASC").format(
                sql.SQL(_LOC_COLS)
            )
        ).fetchall()
    return [_row_to_location(r) for r in rows]


@router.post("/locations", status_code=201)
def create_location(body: LocationIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating city locations")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Location name is required")
    website_url = _clean_optional_url(body.website_url)
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "INSERT INTO city_locations "
                "(name, category, description, address, hours, phone, email, website_url, "
                " amenities, ada_accessible, latitude, longitude, sort_order, is_public) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {}"
            ).format(sql.SQL(_LOC_COLS)),
            (
                name,
                body.category.strip() or "Park & Trail",
                body.description.strip(),
                body.address.strip(),
                body.hours.strip(),
                body.phone.strip(),
                body.email.strip(),
                website_url,
                body.amenities.strip(),
                body.ada_accessible,
                body.latitude,
                body.longitude,
                body.sort_order,
                body.is_public,
            ),
        ).fetchone()
    record_audit(user["username"], "directory.location_create", "directory_location", row["id"], f"Added location: {name}")
    return _row_to_location(row)


@router.patch("/locations/{loc_id}")
def update_location(loc_id: int, body: LocationPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating city locations")
    website_url = _clean_optional_url(body.website_url) if body.website_url is not None else None
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "UPDATE city_locations SET "
                "name = COALESCE(%s, name), "
                "category = COALESCE(%s, category), "
                "description = COALESCE(%s, description), "
                "address = COALESCE(%s, address), "
                "hours = COALESCE(%s, hours), "
                "phone = COALESCE(%s, phone), "
                "email = COALESCE(%s, email), "
                "website_url = COALESCE(%s, website_url), "
                "amenities = COALESCE(%s, amenities), "
                "ada_accessible = COALESCE(%s, ada_accessible), "
                "latitude = CASE WHEN %s THEN %s ELSE latitude END, "
                "longitude = CASE WHEN %s THEN %s ELSE longitude END, "
                "sort_order = COALESCE(%s, sort_order), "
                "is_public = COALESCE(%s, is_public), "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_LOC_COLS)),
            (
                _required_text(body.name, "Location name is required"),
                body.category.strip() if body.category is not None else None,
                body.description.strip() if body.description is not None else None,
                body.address.strip() if body.address is not None else None,
                body.hours.strip() if body.hours is not None else None,
                body.phone.strip() if body.phone is not None else None,
                body.email.strip() if body.email is not None else None,
                website_url,
                body.amenities.strip() if body.amenities is not None else None,
                body.ada_accessible,
                "latitude" in body.model_fields_set,
                body.latitude,
                "longitude" in body.model_fields_set,
                body.longitude,
                body.sort_order,
                body.is_public,
                loc_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Location not found")
    record_audit(user["username"], "directory.location_update", "directory_location", loc_id, f"Updated location #{loc_id}")
    return _row_to_location(row)


@router.delete("/locations/{loc_id}")
def delete_location(loc_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting city locations")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_locations WHERE id = %s RETURNING id, name", (loc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Location not found")
    record_audit(user["username"], "directory.location_delete", "directory_location", loc_id, f"Deleted location #{loc_id}: {row['name']}")
    return {"deleted": True, "id": loc_id}
