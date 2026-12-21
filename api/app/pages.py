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
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import require_not_demo_mode, require_permission
from .db import pool
from .registry import require_public_card_enabled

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
        "url": "/portal",
        "sort_order": 1,
    },
    {
        "label": "Reserve City Hall / Community Room",
        "description": "Check facility availability and submit a rental request.",
        "url": "/#calendar",
        "sort_order": 2,
    },
]


def bootstrap() -> None:
    with pool.connection() as conn:
        from .locks import AdvisoryLock
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.PAGES_SCHEMA,))
        conn.execute(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM city_pages").fetchone()[0] == 0:
            for p in _SEED_PAGES:
                conn.execute(
                    "INSERT INTO city_pages (slug, title, category, summary, body, sort_order, updated_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'system') ON CONFLICT (slug) DO NOTHING",
                    (p["slug"], p["title"], p["category"], p["summary"], p["body"], p["sort_order"]),
                )
        if conn.execute("SELECT COUNT(*) FROM city_quick_links").fetchone()[0] == 0:
            for l in _SEED_LINKS:
                conn.execute(
                    "INSERT INTO city_quick_links (label, description, url, sort_order) "
                    "VALUES (%s, %s, %s, %s)",
                    (l["label"], l["description"], l["url"], l["sort_order"]),
                )


router = APIRouter(prefix="/api/pages", tags=["pages"])


def _slugify(raw: str) -> str:
    s = "".join(c if c.isalnum() else "-" for c in (raw or "").strip().lower()).strip("-")
    while "--" in s:
        s = s.replace("--", "-")
    return s[:60] or "page"


def _row_to_page(r, public_only: bool = False) -> dict:
    out = {
        "id": r[0],
        "slug": r[1],
        "title": r[2],
        "summary": r[3],
        "body": r[4],
        "category": r[5],
        "sort_order": r[6],
        "is_public": bool(r[7]),
        "created_at": r[9].isoformat() if r[9] else None,
        "updated_at": r[10].isoformat() if r[10] else None,
    }
    if not public_only:
        out["updated_by"] = r[8]
    return out


def _row_to_link(r) -> dict:
    return {
        "id": r[0],
        "label": r[1],
        "description": r[2],
        "url": r[3],
        "sort_order": r[4],
        "is_public": bool(r[5]),
        "created_at": r[6].isoformat() if r[6] else None,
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


@router.get("/public", dependencies=[Depends(require_public_card_enabled("pages"))])
def get_public_pages(q: str = Query("", max_length=200)):
    ql = f"%{q.strip()}%"
    with pool.connection() as conn:
        if q.strip():
            p_rows = conn.execute(
                "SELECT id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at "
                "FROM city_pages WHERE is_public = TRUE AND (title ILIKE %s OR summary ILIKE %s OR body ILIKE %s OR category ILIKE %s) "
                "ORDER BY sort_order ASC, title ASC LIMIT 200",
                (ql, ql, ql, ql),
            ).fetchall()
        else:
            p_rows = conn.execute(
                "SELECT id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at "
                "FROM city_pages WHERE is_public = TRUE ORDER BY sort_order ASC, title ASC LIMIT 200"
            ).fetchall()
        l_rows = conn.execute(
            "SELECT id, label, description, url, sort_order, is_public, created_at "
            "FROM city_quick_links WHERE is_public = TRUE ORDER BY sort_order ASC, id ASC LIMIT 200"
        ).fetchall()
    return {
        "pages": [_row_to_page(r, public_only=True) for r in p_rows],
        "quick_links": [_row_to_link(r) for r in l_rows],
    }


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
    base_slug = _slugify(body.slug or title)
    with pool.connection() as conn:
        slug = base_slug
        row = None
        for _ in range(5):
            if conn.execute("SELECT 1 FROM city_pages WHERE slug = %s", (slug,)).fetchone():
                dated = f"{base_slug}-{int(date.today().strftime('%m%d'))}"
                slug = dated
                n = 2
                while conn.execute("SELECT 1 FROM city_pages WHERE slug = %s", (slug,)).fetchone():
                    slug = f"{dated}-{n}"
                    n += 1
            try:
                with conn.transaction():
                    row = conn.execute(
                        "INSERT INTO city_pages (slug, title, summary, body, category, sort_order, is_public, updated_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                        "RETURNING id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at",
                        (slug, title, body.summary.strip(), body.body.strip(), body.category.strip() or "City Services", body.sort_order, body.is_public, user["username"]),
                    ).fetchone()
                break
            except UniqueViolation:
                dated = f"{base_slug}-{int(date.today().strftime('%m%d'))}"
                slug = f"{dated}-{n}" if "n" in locals() else dated
        if row is None:
            raise HTTPException(status_code=409, detail="Page slug already exists")
    record_audit(user["username"], "pages.create", "city_pages", str(row[0]), f"Created page '{title}'")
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
        row = conn.execute(
            "UPDATE city_pages SET "
            "title = COALESCE(%s, title), "
            "summary = COALESCE(%s, summary), "
            "body = COALESCE(%s, body), "
            "category = COALESCE(%s, category), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_public = COALESCE(%s, is_public), "
            "updated_by = %s, updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at",
            (
                clean_title,
                body.summary.strip() if body.summary is not None else None,
                body.body.strip() if body.body is not None else None,
                body.category.strip() if body.category is not None else None,
                body.sort_order,
                body.is_public,
                user["username"],
                page_id,
            ),
        ).fetchone()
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
    record_audit(user["username"], "pages.delete", "city_pages", str(page_id), f"Deleted page #{page_id}: {row[1]}")
    return {"deleted": True, "id": page_id}


LEGAL_TEMPLATES: list[dict[str, str]] = [
    {
        "slug": "accessibility-statement",
        "title": "Accessibility Statement",
        "category": "Legal & Compliance",
        "summary": "WCAG 2.1/2.2 Level AA and ADA Title II digital accessibility statement, shared responsibilities, and feedback channel.",
        "body": (
            "# Accessibility Statement\n\n"
            "Our municipality is committed to ensuring equal digital access for all residents, applicants, and visitors "
            "with disabilities in accordance with **Title II of the Americans with Disabilities Act (ADA, 28 CFR Part 35, Subpart H)** "
            "and the **Web Content Accessibility Guidelines (WCAG) 2.1/2.2 Level AA**.\n\n"
            "## Conformance Status\n\n"
            "This public portal is **designed and actively tested to conform to WCAG 2.1/2.2 Level AA and ADA Title II requirements**. "
            "All active public services—including agendas and minutes, city code, public records and FOIA requests, permit applications, "
            "utility and citation payments, calendar reservations, and online forms—are built with semantic HTML, keyboard operability, "
            "and automated regression checks.\n\n"
            "## Accessibility Measures & Verification\n\n"
            "We work to maintain conformance through automated and manual verification:\n\n"
            "- **Automated Auditing:** Continuous `axe-core` WCAG 2.1/2.2 AA checks across public and staff routes.\n"
            "- **Keyboard-Only Operability:** Full keyboard navigation, skip-to-main-content links, logical tab order, "
            "focus trapping and restoration in modals and drawers, and clearly visible focus indicators.\n"
            "- **Screen Reader Support:** Semantic HTML landmarks, descriptive heading hierarchy, explicit form labels and "
            "error suggestions, and ARIA live regions for status updates and alerts.\n"
            "- **Reflow, Zoom & Motion:** Zero horizontal scrolling at 320px viewport width (400% zoom), contrast checks for "
            "municipal branding colors, and support for `prefers-reduced-motion`.\n"
            "- **Accessible Documents:** Tagged PDF/UA-1 generation via WeasyPrint, a strict-by-default PDF accessibility publish gate, "
            "and approved Accessible HTML companions surfaced alongside public PDFs.\n\n"
            "## Platform vs. Content Responsibility\n\n"
            "Under ADA Title II, digital accessibility is a shared responsibility between the software platform and published municipal content:\n\n"
            "- **Platform:** Templates, navigation, forms, generated PDFs, contrast warnings, and upload guardrails are maintained by the platform.\n"
            "- **Municipal Content:** City staff are responsible for alt text on uploaded images, accessible Word/Excel/PowerPoint source exports, "
            "video captions and transcripts, custom brand color contrast, and documenting any `archived_exempt` historical PDF justifications.\n\n"
            "## Known Limitations\n\n"
            "- **Third-Party Uploaded PDFs:** Legacy or externally prepared PDFs merged into packets or uploaded directly may not meet PDF/UA-1 "
            "until remediated upstream or paired with an approved Accessible HTML companion.\n"
            "- **Third-Party Embeds & External Services:** Optional payment processors, embedded maps, and external video platforms are governed "
            "by their respective providers' accessibility statements.\n"
            "- **Independent Audit:** A formal third-party VPAT 2.5 / Accessibility Conformance Report (ACR) is scheduled separately from internal testing.\n\n"
            "## Feedback, Accommodations & Response SLA\n\n"
            "*(Replace placeholders below before publishing.)*\n\n"
            "- **ADA Coordinator / City Clerk:** `[Name / Title]`\n"
            "- **Email:** `[accessibility@yourcity.gov]`\n"
            "- **Phone:** `[Phone Number]`\n"
            "- **Response SLA:** We aim to acknowledge accessibility feedback and accommodation requests within **2 business days**.\n"
            "- **Last Reviewed:** `[Month Year]`\n\n"
            "Formal ADA Title II grievances may be filed with the City Clerk's Office."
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


@router.get("/legal-templates")
def list_legal_templates(_: dict = Depends(require_permission("pages.manage"))):
    return LEGAL_TEMPLATES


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
        row = conn.execute(
            "INSERT INTO city_quick_links (label, description, url, sort_order, is_public) "
            "VALUES (%s, %s, %s, %s, %s) "
            "RETURNING id, label, description, url, sort_order, is_public, created_at",
            (label, body.description.strip(), url, body.sort_order, body.is_public),
        ).fetchone()
    record_audit(user["username"], "pages.quick_link_create", "quick_link", str(row[0]), f"Created quick link '{label}'")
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
    record_audit(user["username"], "pages.quick_link_update", "quick_link", str(link_id), f"Updated quick link #{link_id}: {row[1]}")
    return _row_to_link(row)


@router.delete("/quick-links/{link_id}")
def delete_quick_link(link_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting quick links")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_quick_links WHERE id = %s RETURNING id, label", (link_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
    record_audit(user["username"], "pages.quick_link_delete", "quick_link", str(link_id), f"Deleted quick link #{link_id}: {row[1]}")
    return {"deleted": True, "id": link_id}
