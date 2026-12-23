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

"""The legal pages a city can start from, and keeping its accessibility statement true."""
import hashlib

from fastapi import HTTPException
from psycopg.errors import UndefinedTable

from .. import page_queries as queries
from ..audit import record_audit
from ..db import pool
from ..pdf_accessibility.companions import get_accessibility_contact
from ..rows import Conn

STATEMENT_SLUG = "accessibility-statement"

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


def statement_template() -> dict[str, str]:
    return next(t for t in LEGAL_TEMPLATES if t["slug"] == STATEMENT_SLUG)


def _replace_statement(conn: Conn, page_id: int, username: str) -> None:
    template = statement_template()
    queries.update_page(conn, page_id, {"body": template["body"], "summary": template["summary"]}, username, "id")


def upgrade_generated_statement(conn: Conn) -> bool:
    row = queries.lock_page_by_slug(conn, STATEMENT_SLUG)
    if not row or hashlib.sha256((row["body"] or "").strip().encode()).hexdigest() not in _OLD_STATEMENT_HASHES:
        return False
    _replace_statement(conn, row["id"], "system:statement-update")
    record_audit(
        "system", "pages.statement_updated", "city_pages", str(row["id"]),
        "Replaced the unedited generated accessibility statement, which overstated conformance", conn=conn,
    )
    return True


def fill_statement_tokens(conn: Conn, pages: list[dict]) -> None:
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


def add_legal_pages(username: str) -> tuple[list[str], list[str]]:
    """Add the legal pages the city does not have. Returns the slugs added and those it already had.

    They start hidden: the text has to be reviewed and its placeholders filled in before it is published.
    """
    created: list[str] = []
    skipped: list[str] = []
    with pool.connection() as conn:
        for position, template in enumerate(LEGAL_TEMPLATES, start=90):
            values = {**template, "sort_order": position, "is_public": False, "updated_by": username}
            (created if queries.insert_page_if_new(conn, values) else skipped).append(template["slug"])
    return created, skipped


def use_current_template(username: str) -> int:
    """Replace the statement's text, whatever it says now. Returns the page's id."""
    with pool.connection() as conn:
        row = queries.lock_page_by_slug(conn, STATEMENT_SLUG)
        if not row:
            raise HTTPException(status_code=404, detail="There is no accessibility statement page yet")
        _replace_statement(conn, row["id"], username)
        # The replaced text is kept in the audit log so it can be recovered
        record_audit(
            username, "pages.statement_replaced", "city_pages", str(row["id"]),
            f"Replaced the accessibility statement with the current template. Previous text: {(row['body'] or '')[:4000]}",
            conn=conn,
        )
    return row["id"]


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
