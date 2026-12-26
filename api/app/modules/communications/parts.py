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


"""What the website and communications add to the shared pages: search, figures, the bell and My Account."""
from .blog.notifications import blog_comment_items
from ...search_words import INFORMATION, RECORD
from ...civic_time import CITY_TODAY_SQL
from .notices.categories import off_notice_categories
from .forms import form_submission_items
from ...module_parts import AccountPage, LinkPreview
from .notices import notice_response_items
from ...notification_items import Bell, table_exists
from ...registry import is_feature_enabled, is_public_card_enabled
from ...rows import Conn, returned_row
from ...search_words import each_word


def _search_pages(conn: Conn, like: str) -> list[dict]:
    """City pages and quick links."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT title, summary, category, slug FROM city_pages "
        "WHERE is_public = TRUE AND concat_ws(' ', title, summary, body) ILIKE ALL(%s) "
        "ORDER BY sort_order ASC, title ASC LIMIT 6",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "pages",
            "tier": INFORMATION,
            "module_label": "City Info",
            "title": r["title"],
            "subtitle": r["summary"] or r["category"] or "",
            "tab": "pages",
            "slug": r["slug"],
        })
    for r in conn.execute(
        "SELECT label, description, url FROM city_quick_links "
        "WHERE is_public = TRUE AND concat_ws(' ', label, description) ILIKE ALL(%s) "
        "ORDER BY sort_order ASC LIMIT 4",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "pages",
            "tier": INFORMATION,
            "module_label": "Quick Link",
            "title": r["label"],
            "subtitle": r["description"] or r["url"],
            "tab": "pages",
            "href": r["url"],
        })
    return results


def _search_notices(conn: Conn, like: str) -> list[dict]:
    """Published notices and news."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT id, title, summary, category FROM city_notices "
        f"WHERE is_published = TRUE AND publish_at <= now() AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) "
        "AND concat_ws(' ', title, summary, body) ILIKE ALL(%s) AND NOT (category = ANY(%s)) "
        "ORDER BY is_pinned DESC, publish_at DESC LIMIT 6",
        (each_word(like), off_notice_categories()),
    ).fetchall():
        results.append({
            "module_id": "notices",
            "tier": RECORD,
            "module_label": "Notice / News",
            "title": r["title"],
            "subtitle": r["summary"] or r["category"].replace("_", " ").title(),
            "tab": "notices",
            "slug": str(r["id"]),
        })
    return results


def _search_blog(conn: Conn, like: str) -> list[dict]:
    """Published posts in public categories."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT p.title, p.lead_in, c.name, p.slug FROM blog_posts p "
        "JOIN blog_categories c ON c.id = p.category_id "
        "WHERE c.is_public = TRUE AND p.is_published = TRUE "
        f"AND p.publish_at <= now() AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
        "AND concat_ws(' ', p.title, p.lead_in, p.body, p.tags::text) ILIKE ALL(%s) "
        "ORDER BY p.is_featured DESC, p.publish_at DESC LIMIT 6",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "blog",
            "tier": RECORD,
            "module_label": "Blog Post",
            "title": r["title"],
            "subtitle": r["lead_in"] or r["name"],
            "tab": "blog",
            "slug": r["slug"],
        })
    return results


def _search_forms(conn: Conn, like: str) -> list[dict]:
    """Open public forms and polls."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT id, title, description, form_kind FROM city_forms "
        f"WHERE is_public = TRUE AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL}) "
        "AND concat_ws(' ', title, description) ILIKE ALL(%s) "
        "ORDER BY sort_order ASC LIMIT 6",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "forms",
            "module_label": "Poll" if r["form_kind"] == "poll" else "Form",
            "title": r["title"],
            "subtitle": r["description"] or "",
            "tab": "forms",
            "slug": str(r["id"]),
        })
    return results


def _search_directory(conn: Conn, like: str) -> list[dict]:
    """Contacts, FAQs, community resources, parks and other places, and board seats."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT name, title_role, department FROM city_directory_entries "
        "WHERE is_public = TRUE AND concat_ws(' ', name, title_role, department) ILIKE ALL(%s) "
        "ORDER BY is_elected DESC, sort_order ASC LIMIT 5",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "Directory",
            "title": r["name"],
            "subtitle": " · ".join(x for x in (r["title_role"], r["department"]) if x),
            "tab": "directory",
        })
    for r in conn.execute(
        "SELECT question, category FROM city_faqs "
        "WHERE is_public = TRUE AND concat_ws(' ', question, answer) ILIKE ALL(%s) "
        "ORDER BY sort_order ASC LIMIT 5",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "FAQ",
            "title": r["question"],
            "subtitle": r["category"],
            "tab": "directory",
        })
    if is_feature_enabled("communications", "resources"):
        for r in conn.execute(
            "SELECT name, category, address FROM city_community_resources "
            "WHERE is_public = TRUE AND concat_ws(' ', name, category, description, address) ILIKE ALL(%s) "
            "ORDER BY is_featured DESC, sort_order ASC, name ASC LIMIT 5",
            (each_word(like),),
        ).fetchall():
            results.append({
                "module_id": "directory",
                "module_label": "Community Resource",
                "title": r["name"],
                "subtitle": " · ".join(x for x in (r["category"], r["address"]) if x),
                "tab": "directory",
            })
    for r in conn.execute(
        "SELECT name, category, address FROM city_locations "
        "WHERE is_public = TRUE AND concat_ws(' ', name, category, description, address, amenities) ILIKE ALL(%s) "
        "ORDER BY sort_order ASC, name ASC LIMIT 5",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "Location",
            "title": r["name"],
            "subtitle": " · ".join(x for x in (r["category"], r["address"]) if x),
            "tab": "directory",
        })
    for r in conn.execute(
        "SELECT board_name, seat_name, member_name, is_vacant FROM city_board_members "
        "WHERE is_public = TRUE AND concat_ws(' ', board_name, seat_name, member_name) ILIKE ALL(%s) "
        "ORDER BY board_name ASC, sort_order ASC LIMIT 5",
        (each_word(like),),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "Board / Commission",
            "title": f"{r['board_name']}{f' — {r["seat_name"]}' if r['seat_name'] else ''}",
            "subtitle": "Vacant Seat (Open)" if r["is_vacant"] else (r["member_name"] or "Appointed Seat"),
            "tab": "directory",
        })
    return results


def search(conn: Conn, like: str) -> list[dict]:
    """Each public section of the website that is showing."""
    results: list[dict] = []
    if is_public_card_enabled("pages"):
        results += _search_pages(conn, like)
    if is_public_card_enabled("notices"):
        results += _search_notices(conn, like)
    if is_public_card_enabled("blog") and is_feature_enabled("communications", "blog"):
        results += _search_blog(conn, like)
    if is_public_card_enabled("forms"):
        results += _search_forms(conn, like)
    if is_public_card_enabled("directory"):
        results += _search_directory(conn, like)
    return results


def public_figures(conn: Conn) -> list[dict]:
    """Counts for the public transparency page. They name nobody."""
    nt = returned_row(conn.execute(
        "SELECT COUNT(*) FROM city_notices WHERE is_published = TRUE AND publish_at <= now() AND category IN ('bid','bid_rfp','job') "
        f"AND NOT category = ANY(%s) AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) "
        f"AND (deadline_at IS NULL OR deadline_at >= {CITY_TODAY_SQL})",
        (off_notice_categories(),),
    ))[0]
    return [{"label": "Open RFPs / Bids & Jobs", "value": int(nt), "tab": "notices"}]


def action_items(bell: Bell) -> list[dict]:
    """Form submissions, blog comments and notice responses."""
    if bell.is_resident:
        return []
    items: list[dict] = []
    if table_exists(bell.cur, "city_form_submissions") and bell.shows("forms_submitted", "forms.manage"):
        items += form_submission_items(bell.cur)
    if table_exists(bell.cur, "blog_comments") and bell.shows("blog_comment_pending", "blog.manage"):
        items += blog_comment_items(bell.cur)
    if table_exists(bell.cur, "city_notice_responses") and bell.shows("notices_responses", "notices.manage"):
        items += notice_response_items(bell.cur)
    return items


def account_submissions(page: AccountPage) -> list[dict]:
    """Forms submitted with this address."""
    if not page.email:
        return []
    f_rows = page.conn.execute(
        "SELECT s.id, s.form_id, f.title, f.form_kind, s.status, s.created_at "
        "FROM city_form_submissions s JOIN city_forms f ON f.id = s.form_id "
        "WHERE LOWER(s.submitter_email) = LOWER(%s) ORDER BY s.id DESC LIMIT %s OFFSET %s",
        (page.email, page.limit, page.offset),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "form_id": r["form_id"],
            "form_title": r["title"],
            "form_kind": r["form_kind"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in f_rows
    ]


def submission_totals(submissions: list[dict]) -> dict[str, int]:
    return {"form_submissions": len(submissions)}


def preview_post(conn: Conn, key: str) -> LinkPreview | None:
    """A link to a blog post."""
    if not is_feature_enabled("communications", "blog"):
        return None
    r = conn.execute(
        "SELECT p.id, p.title, p.lead_in, (p.image_key != '') AS has_image FROM blog_posts p "
        "JOIN blog_categories c ON c.id = p.category_id "
        "WHERE p.slug = %s AND c.is_public = TRUE AND p.is_published = TRUE "
        f"AND p.publish_at <= now() AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) LIMIT 1",
        (key,),
    ).fetchone()
    return LinkPreview(
        r["title"], (r["lead_in"] or "").strip(), f"/api/blog/public/posts/{r['id']}/image" if r["has_image"] else "",
    ) if r else None


def preview_page(conn: Conn, key: str) -> LinkPreview | None:
    """A link to a city page, by its number or its name in the address."""
    column = "id" if key.isdigit() else "slug"
    r = conn.execute(
        f"SELECT title, summary FROM city_pages WHERE {column} = %s AND is_public = TRUE LIMIT 1",
        (int(key) if key.isdigit() else key,),
    ).fetchone()
    return LinkPreview(r["title"], (r["summary"] or "").strip()) if r else None


def preview_notice(conn: Conn, key: str) -> LinkPreview | None:
    """A link to a notice."""
    if not key.isdigit():
        return None
    r = conn.execute(
        "SELECT title, summary FROM city_notices "
        "WHERE id = %s AND is_published = TRUE AND publish_at <= now() AND NOT category = ANY(%s) "
        f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) LIMIT 1",
        (int(key), off_notice_categories()),
    ).fetchone()
    return LinkPreview(r["title"], (r["summary"] or "").strip()) if r else None


def preview_form(conn: Conn, key: str) -> LinkPreview | None:
    """A link to a form."""
    if not key.isdigit():
        return None
    r = conn.execute(
        "SELECT title, description FROM city_forms "
        f"WHERE id = %s AND is_public = TRUE AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL}) LIMIT 1",
        (int(key),),
    ).fetchone()
    return LinkPreview(r["title"], (r["description"] or "").strip()) if r else None
