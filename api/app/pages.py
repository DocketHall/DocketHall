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

"""Custom City Info Pages & Quick Links module."""
import hashlib

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg.errors import UndefinedTable, UniqueViolation
from pydantic import BaseModel, Field

from .paging import Limit, Offset, cut_pages
from .civic_time import city_today
from .audit import record_audit
from .auth.config import is_demo_mode, require_not_demo_mode
from .auth.sessions import require_permission
from .db import pool
from . import page_queries
from .registry import require_public_card_enabled
from .slugs import slugify
from .locks import AdvisoryLock
from .pdf_accessibility.companions import get_accessibility_contact
from . import migrations
from .pages_models import PublicPagesOut
from .rows import Conn, returned_row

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

_SEED_PAGES = [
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

_SEED_LINKS = [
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
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM city_pages"))[0] == 0:
            for p in _SEED_PAGES:
                conn.execute(
                    "INSERT INTO city_pages (slug, title, category, summary, body, sort_order, updated_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'system') ON CONFLICT (slug) DO NOTHING",
                    (p["slug"], p["title"], p["category"], p["summary"], p["body"], p["sort_order"]),
                )
        _upgrade_generated_statement(conn)
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM city_quick_links"))[0] == 0:
            for l in _SEED_LINKS:
                conn.execute(
                    "INSERT INTO city_quick_links (label, description, url, sort_order) "
                    "VALUES (%s, %s, %s, %s)",
                    (l["label"], l["description"], l["url"], l["sort_order"]),
                )


router = APIRouter(prefix="/api/pages", tags=["pages"])


def _row_to_page(r, public_only: bool = False) -> dict:
    out = {
        "id": r["id"],
        "slug": r["slug"],
        "title": r["title"],
        "summary": r["summary"],
        "body": r["body"],
        "category": r["category"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }
    if not public_only:
        out["updated_by"] = r["updated_by"]
    return out


def _row_to_link(r) -> dict:
    return {
        "id": r["id"],
        "label": r["label"],
        "description": r["description"],
        "url": r["url"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


class PageIn(BaseModel):
    title: str = Field(..., max_length=200)
    slug: str = Field("", max_length=100)
    summary: str = Field("", max_length=1000)
    body: str = Field("", max_length=100000)
    category: str = Field("City Services", max_length=100)
    sort_order: int = 0
    is_public: bool = True


class PagePatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    summary: str | None = Field(None, max_length=1000)
    body: str | None = Field(None, max_length=100000)
    category: str | None = Field(None, max_length=100)
    sort_order: int | None = None
    is_public: bool | None = None


class QuickLinkIn(BaseModel):
    label: str = Field(..., max_length=200)
    description: str = Field("", max_length=1000)
    url: str = Field(..., max_length=2048)
    sort_order: int = 0
    is_public: bool = True


class QuickLinkPatch(BaseModel):
    label: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=1000)
    url: str | None = Field(None, max_length=2048)
    sort_order: int | None = None
    is_public: bool | None = None


@router.get("/public", dependencies=[Depends(require_public_card_enabled("pages"))], response_model=PublicPagesOut, response_model_exclude_unset=True)
def get_public_pages(
    response: Response, q: str = Query("", max_length=200), limit: Limit = 200, offset: Offset = 0,
):
    ql = f"%{q.strip()}%"
    page = (limit + 1, offset)
    with pool.connection() as conn:
        if q.strip():
            p_rows = conn.execute(
                "SELECT id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at "
                "FROM city_pages WHERE is_public = TRUE AND (title ILIKE %s OR summary ILIKE %s OR body ILIKE %s OR category ILIKE %s) "
                "ORDER BY sort_order ASC, title ASC, id ASC LIMIT %s OFFSET %s",
                (ql, ql, ql, ql, *page),
            ).fetchall()
        else:
            p_rows = conn.execute(
                "SELECT id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at "
                "FROM city_pages WHERE is_public = TRUE ORDER BY sort_order ASC, title ASC, id ASC LIMIT %s OFFSET %s",
                page,
            ).fetchall()
        l_rows = conn.execute(
            "SELECT id, label, description, url, sort_order, is_public, created_at "
            "FROM city_quick_links WHERE is_public = TRUE ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s",
            page,
        ).fetchall()
    cut = cut_pages(response, {"pages": p_rows, "quick_links": l_rows}, limit, offset)
    public_pages = [_row_to_page(r, public_only=True) for r in cut["pages"]]
    with pool.connection() as conn:
        _fill_statement_tokens(conn, public_pages)
    return {
        "pages": public_pages,
        "quick_links": [_row_to_link(r) for r in cut["quick_links"]],
    }


_PAGE_COLS = "id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at"


@router.get("")
def list_pages(_: dict = Depends(require_permission("pages.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at "
            "FROM city_pages ORDER BY sort_order ASC, title ASC"
        ).fetchall()
    return [_row_to_page(r) for r in rows]


@router.post("", status_code=201)
def create_page(body: PageIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Creating city pages")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Page title is required")
    base_slug = slugify(body.slug or title, "page", 60)
    with pool.connection() as conn:
        slug = base_slug
        row = None
        for _ in range(5):
            if conn.execute("SELECT 1 FROM city_pages WHERE slug = %s", (slug,)).fetchone():
                dated = f"{base_slug}-{int(city_today(conn).strftime('%m%d'))}"
                slug = dated
                n = 2
                while conn.execute("SELECT 1 FROM city_pages WHERE slug = %s", (slug,)).fetchone():
                    slug = f"{dated}-{n}"
                    n += 1
            try:
                with conn.transaction():
                    row = page_queries.insert_page(conn, {
                        "slug": slug,
                        "title": title,
                        "summary": body.summary.strip(),
                        "body": body.body.strip(),
                        "category": body.category.strip() or "City Services",
                        "sort_order": body.sort_order,
                        "is_public": body.is_public,
                        "updated_by": user["username"],
                    }, _PAGE_COLS)
                break
            except UniqueViolation:
                dated = f"{base_slug}-{int(city_today(conn).strftime('%m%d'))}"
                slug = f"{dated}-{n}" if "n" in locals() else dated
        if row is None:
            raise HTTPException(status_code=409, detail="Page slug already exists")
    record_audit(user["username"], "pages.create", "city_pages", str(row["id"]), f"Created page '{title}'")
    return _row_to_page(row)


@router.patch("/{page_id}")
def update_page(page_id: int, body: PagePatch, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Updating city pages")
    clean_title = None
    if body.title is not None:
        clean_title = body.title.strip()
        if not clean_title:
            raise HTTPException(status_code=400, detail="Page title cannot be empty")
    with pool.connection() as conn:
        sent = {
            "title": clean_title,
            "summary": body.summary.strip() if body.summary is not None else None,
            "body": body.body.strip() if body.body is not None else None,
            "category": body.category.strip() if body.category is not None else None,
            "sort_order": body.sort_order,
            "is_public": body.is_public,
        }
        changes = {name: value for name, value in sent.items() if value is not None}
        row = page_queries.update_page(conn, page_id, changes, user["username"], _PAGE_COLS)
        if not row:
            raise HTTPException(status_code=404, detail="Page not found")
    record_audit(user["username"], "pages.update", "city_pages", str(page_id), f"Updated page #{page_id}")
    return _row_to_page(row)


@router.delete("/{page_id}")
def delete_page(page_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting city pages")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_pages WHERE id = %s RETURNING id, title", (page_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Page not found")
    record_audit(user["username"], "pages.delete", "city_pages", str(page_id), f"Deleted page #{page_id}: {row['title']}")
    return {"deleted": True, "id": page_id}


LEGAL_TEMPLATES: list[dict[str, str]] = [
    {
        "slug": "accessibility-statement",
        "title": "Accessibility Statement",
        "category": "Legal & Compliance",
        "summary": "Where this site does not yet meet WCAG 2.1 Level AA, what is being done, and how to get help.",
        "body": (
            "# Accessibility Statement\n\n"
            "We want everyone, including people with disabilities, to be able to use this site and the documents on it. "
            "Our goal is to meet the **Web Content Accessibility Guidelines (WCAG) 2.1, Level AA**, "
            "as required by Title II of the Americans with Disabilities Act.\n\n"
            "## Conformance status\n\n"
            "This site **partially conforms** to WCAG 2.1 Level AA. Some content does not yet meet it.\n\n"
            "## What does not conform\n\n"
            "- **Older PDF files:** many lack headings, table headers, image descriptions, a title or a language.\n"
            "- **Scanned agenda packets and other scans:** some pages are pictures that screen readers cannot read.\n"
            "- **Word, Excel and PowerPoint files:** some lack headings, table headers or image descriptions.\n"
            "- **Material from others:** documents from applicants and vendors, and outside services such as payment, "
            "map and video sites, may not conform.\n\n"
            "## What we are doing\n\n"
            "- New uploads are checked automatically, and staff are warned or stopped when a file fails. "
            "Automatic checks cannot find every problem.\n"
            "- We are replacing documents with web pages where we can, and repairing files people need.\n\n"
            "{{accessibility_timeline}}\n\n"
            "## Get help or report a problem\n\n"
            "Ask for any document or information in a form you can use. Use the request button beside a document, "
            "or contact us:\n\n"
            "{{accessibility_contact}}\n\n"
            "You may also file a formal ADA grievance with the City Clerk's Office."
        ),
    },
    {
        "slug": "privacy-policy",
        "title": "Privacy Policy & Data Practices",
        "category": "Legal & Compliance",
        "summary": "How resident information submitted through public portals is collected, retained, and disclosed.",
        "body": (
            "# Privacy Policy & Public Data Practices\n\n"
            "Information submitted through this municipal portal is used to process permits, public records requests, "
            "service requests, utility billing, and facility reservations.\n\n"
            "## Public Records & Confidentiality\n\n"
            "Submissions to government entities may be subject to state open-records / data-practices statutes. "
            "Confidential complainant contact information and private account details are restricted to authorized staff "
            "and excluded from public logs."
        ),
    },
    {
        "slug": "terms-of-use",
        "title": "Portal Terms of Use",
        "category": "Legal & Compliance",
        "summary": "Terms governing use of online municipal services, payments, and public records.",
        "body": (
            "# Portal Terms of Use\n\n"
            "By using this municipal portal, you agree to provide accurate information on permit applications, "
            "facility reservations, and official filings. Submission of an application does not constitute final "
            "approval until reviewed and issued by authorized municipal staff.\n\n"
            "## Official Records\n\n"
            "While we strive to keep all online schedules, codes, and notices current, official signed records "
            "maintained by the City Clerk govern in the event of any discrepancy."
        ),
    },
]


# SHA-256 of the accessibility statement text earlier versions generated. A stored page that still matches
# one of them was never edited by staff, so it can be brought up to date; any other text is left alone.
_OLD_STATEMENT_HASHES = frozenset({
    "221d9bbba9d68fd063d2eab89f89e14cc77c230a87873ad071dd9b1438a476c9",
    "a299d496dbe1eaf0ab16fcf9a8f015dee6781fb711ddc584acde8541d86b4739",
    "a7520ccc9a04bfad93a714410dffe8f358c96ddea82670e16c80f829d014fcb0",
})


def _statement_template() -> dict[str, str]:
    return next(t for t in LEGAL_TEMPLATES if t["slug"] == "accessibility-statement")


def _upgrade_generated_statement(conn: Conn) -> bool:
    row = conn.execute("SELECT id, body FROM city_pages WHERE slug = 'accessibility-statement' FOR UPDATE").fetchone()
    if not row or hashlib.sha256((row["body"] or "").strip().encode()).hexdigest() not in _OLD_STATEMENT_HASHES:
        return False
    tpl = _statement_template()
    conn.execute(
        "UPDATE city_pages SET body = %s, summary = %s, updated_by = 'system:statement-update', updated_at = now() "
        "WHERE id = %s",
        (tpl["body"], tpl["summary"], row["id"]),
    )
    record_audit(
        "system", "pages.statement_updated", "city_pages", str(row["id"]),
        "Replaced the unedited generated accessibility statement, which overstated conformance", conn=conn,
    )
    return True


def accessibility_statement_warnings(conn: Conn) -> list[str]:
    """What the published accessibility statement still gets wrong."""
    row = conn.execute("SELECT body FROM city_pages WHERE slug = 'accessibility-statement'").fetchone()
    body = (row["body"] or "").lower() if row else ""
    out: list[str] = []
    if "fully conforms" in body or "fully compliant" in body:
        out.append("The accessibility statement page still claims full conformance. Edit it, or replace it with the current template.")
    if "[phone number]" in body or "[name / title]" in body or "@yourcity.gov" in body:
        out.append("The accessibility statement page still contains placeholder contact details.")
    return out


def _fill_statement_tokens(conn: Conn, pages: list[dict]) -> None:
    """Show the configured contact and target date where a page asks for them."""
    wanted = [p for p in pages if "{{accessibility_" in p["body"]]
    if not wanted:
        return

    try:
        with conn.transaction():
            contact = get_accessibility_contact(conn)
    except UndefinedTable:
        contact = {}
    lines = []
    who = ", ".join(x for x in (contact.get("contact_name"), contact.get("contact_title")) if x)
    if who:
        lines.append(f"- **Contact:** {who}")
    if contact.get("contact_phone"):
        lines.append(f"- **Phone:** {contact['contact_phone']}")
    if contact.get("contact_email"):
        lines.append(f"- **Email:** {contact['contact_email']}")
    if not (contact.get("contact_phone") or contact.get("contact_email")):
        lines.append("A direct phone number and email have not been published yet. Please contact City Hall.")
    else:
        lines.append(f"- We aim to answer within **{contact.get('response_business_days', 5)} business days** (Monday to Friday).")
    target = contact.get("remediation_target")
    timeline = f"**Target:** {target}" if target else "We have not yet set a date for fixing older documents."
    for page in wanted:
        page["body"] = page["body"].replace("{{accessibility_contact}}", "\n".join(lines))
        page["body"] = page["body"].replace("{{accessibility_timeline}}", timeline)


@router.post("/seed-legal-templates")
def seed_legal_templates(user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Seeding legal template pages")
    # Created hidden: the text has to be reviewed and its placeholders filled in before it is published.
    created: list[str] = []
    skipped: list[str] = []
    with pool.connection() as conn:
        for idx, tpl in enumerate(LEGAL_TEMPLATES):
            row = conn.execute(
                "INSERT INTO city_pages (slug, title, summary, body, category, sort_order, is_public, updated_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s) "
                "ON CONFLICT (slug) DO NOTHING RETURNING id",
                (tpl["slug"], tpl["title"], tpl["summary"], tpl["body"], tpl["category"], 90 + idx, user["username"]),
            ).fetchone()
            if row:
                created.append(tpl["slug"])
            else:
                skipped.append(tpl["slug"])
    if created:
        record_audit(user["username"], "pages.seed_legal_templates", "city_pages", "legal_templates", f"Created {', '.join(created)}")
    return {"created": created, "skipped": skipped}


@router.post("/accessibility-statement/use-current-template")
def use_current_accessibility_statement(user: dict = Depends(require_permission("pages.manage"))):
    """Replace the statement's text with the current template, at a person's explicit request."""
    require_not_demo_mode("Updating the accessibility statement")
    tpl = _statement_template()
    with pool.connection() as conn:
        row = conn.execute("SELECT id, body FROM city_pages WHERE slug = 'accessibility-statement' FOR UPDATE").fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="There is no accessibility statement page yet")
        conn.execute(
            "UPDATE city_pages SET body = %s, summary = %s, updated_by = %s, updated_at = now() WHERE id = %s",
            (tpl["body"], tpl["summary"], user["username"], row["id"]),
        )
        # The replaced text is kept in the audit log so it can be recovered
        record_audit(
            user["username"], "pages.statement_replaced", "city_pages", str(row["id"]),
            f"Replaced the accessibility statement with the current template. Previous text: {(row['body'] or '')[:4000]}",
            conn=conn,
        )
    return {"updated": True, "id": row["id"]}


@router.get("/quick-links")
def list_quick_links(_: dict = Depends(require_permission("pages.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, label, description, url, sort_order, is_public, created_at "
            "FROM city_quick_links ORDER BY sort_order ASC, id ASC"
        ).fetchall()
    return [_row_to_link(r) for r in rows]


def _validate_quick_link_url(raw: str) -> str:
    raw_str = raw or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Quick link URL contains invalid characters")
    val = raw_str.strip()
    if not val:
        raise HTTPException(status_code=400, detail="Label and URL are required")
    low = val.lower()
    is_http = low.startswith("http://") or low.startswith("https://")
    is_safe_rel = val.startswith("/") and not val.startswith("//")
    if not (is_http or is_safe_rel):
        raise HTTPException(
            status_code=400,
            detail="Quick link URL must start with http://, https://, or a relative / path",
        )
    return val


@router.post("/quick-links", status_code=201)
def create_quick_link(body: QuickLinkIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Creating quick links")
    label = body.label.strip()
    if not label:
        raise HTTPException(status_code=400, detail="Label and URL are required")
    url = _validate_quick_link_url(body.url)
    with pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO city_quick_links (label, description, url, sort_order, is_public) "
            "VALUES (%s, %s, %s, %s, %s) "
            "RETURNING id, label, description, url, sort_order, is_public, created_at",
            (label, body.description.strip(), url, body.sort_order, body.is_public),
        ))
    record_audit(user["username"], "pages.quick_link_create", "quick_link", str(row["id"]), f"Created quick link '{label}'")
    return _row_to_link(row)


@router.patch("/quick-links/{link_id}")
def update_quick_link(link_id: int, body: QuickLinkPatch, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Updating quick links")
    clean_label = None
    if body.label is not None:
        clean_label = body.label.strip()
        if not clean_label:
            raise HTTPException(status_code=400, detail="Quick link label cannot be empty")
    clean_url = _validate_quick_link_url(body.url) if body.url is not None else None
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE city_quick_links SET "
            "label = COALESCE(%s, label), "
            "description = COALESCE(%s, description), "
            "url = COALESCE(%s, url), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_public = COALESCE(%s, is_public) "
            "WHERE id = %s "
            "RETURNING id, label, description, url, sort_order, is_public, created_at",
            (
                clean_label,
                body.description.strip() if body.description is not None else None,
                clean_url,
                body.sort_order,
                body.is_public,
                link_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
    record_audit(user["username"], "pages.quick_link_update", "quick_link", str(link_id), f"Updated quick link #{link_id}: {row['label']}")
    return _row_to_link(row)


@router.delete("/quick-links/{link_id}")
def delete_quick_link(link_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting quick links")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_quick_links WHERE id = %s RETURNING id, label", (link_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
    record_audit(user["username"], "pages.quick_link_delete", "quick_link", str(link_id), f"Deleted quick link #{link_id}: {row['label']}")
    return {"deleted": True, "id": link_id}
