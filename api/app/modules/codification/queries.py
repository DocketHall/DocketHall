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

"""The SQL behind the City Code screens. The rules are in ``tree``, ``services``, ``pictures`` and ``code_pdfs``."""
from __future__ import annotations

from psycopg import sql

from ...text.search_words import containing
from ...registry.offers import CitedSection, CodeCitations
from ...db.rows import Conn, Row, returned_row
from ...saving.writes import NOW, insert_row, update_row
from .published import VISIBLE_SECTIONS_CTE

_CHAPTER_COLS = "id, code_prefix, title, description, sort_order, is_published"
SECTION_COLS = (
    "id", "chapter_id", "parent_id", "node_type", "section_number", "article", "title", "summary", "body",
    "ordinance_ref", "effective_date", "source_pdf_url", "object_key", "sort_order", "is_published", "updated_at",
)


def code_version(conn: Conn) -> str:
    """A text that is another one after any change to a chapter or a section. It reads none of the code itself.

    ``xmin`` is the transaction that last wrote the row.
    """
    return returned_row(conn.execute(
        "SELECT md5(concat("
        "  (SELECT string_agg(id || ' ' || xmin::text, ',' ORDER BY id) FROM code_chapters), ';', "
        "  (SELECT string_agg(id || ' ' || xmin::text, ',' ORDER BY id) FROM code_sections)"
        ")) AS version"
    ))["version"]


def _published(only: bool) -> sql.SQL:
    return sql.SQL("WHERE is_published = TRUE ") if only else sql.SQL("")


# ------------------------------------------------------------------ chapters


def chapters(conn: Conn, published_only: bool) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT id, code_prefix, title, description, sort_order, is_published "
            "FROM code_chapters {}ORDER BY sort_order ASC, code_prefix ASC"
        ).format(_published(published_only))
    ).fetchall()


def insert_chapter(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "code_chapters", values, returning=_CHAPTER_COLS)


def update_chapter(conn: Conn, chapter_id: int, changes: dict) -> Row | None:
    return update_row(conn, "code_chapters", changes, {"id": chapter_id}, returning=_CHAPTER_COLS)


def lock_chapter(conn: Conn, chapter_id: int) -> bool:
    return conn.execute("SELECT id FROM code_chapters WHERE id = %s FOR UPDATE", (chapter_id,)).fetchone() is not None


def lock_hidden_chapter(conn: Conn, chapter_id: int) -> bool:
    """Lock a chapter, and say whether residents cannot read it."""
    row = conn.execute("SELECT is_published FROM code_chapters WHERE id = %s FOR UPDATE", (chapter_id,)).fetchone()
    return row is not None and not row["is_published"]


def section_ids(conn: Conn, chapter_id: int) -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM code_sections WHERE chapter_id = %s", (chapter_id,)).fetchall()]


def lock_chapter_of(conn: Conn, section_id: int) -> None:
    conn.execute(
        "SELECT id FROM code_chapters WHERE id = (SELECT chapter_id FROM code_sections WHERE id = %s) FOR UPDATE",
        (section_id,),
    )


def delete_chapter(conn: Conn, chapter_id: int) -> Row:
    return returned_row(conn.execute("DELETE FROM code_chapters WHERE id = %s RETURNING id, code_prefix, title", (chapter_id,)))


# ------------------------------------------------------------------ reading sections


def other_chapter_using_number(conn: Conn, section_number: str, chapter_id: int) -> str | None:
    """The prefix of another chapter that has a section with this number, whatever its capitals.

    Links and citations go by the number alone, so a second one could never be opened. Articles, divisions
    and series repeat their numbers from chapter to chapter, and are not counted.
    """
    row = conn.execute(
        "SELECT c.code_prefix FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE COALESCE(s.node_type, 'section') IN ('', 'section') AND LOWER(TRIM(s.section_number)) = LOWER(TRIM(%s)) "
        "AND s.chapter_id <> %s ORDER BY c.sort_order, s.id LIMIT 1",
        (section_number, chapter_id),
    ).fetchone()
    return row["code_prefix"] if row else None


def sections(conn: Conn, published_only: bool) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT id, chapter_id, parent_id, node_type, section_number, article, title, summary, body, "
            "       ordinance_ref, effective_date, source_pdf_url, object_key, "
            "       sort_order, is_published, updated_at "
            "FROM code_sections {}ORDER BY sort_order ASC, section_number ASC, id ASC"
        ).format(_published(published_only))
    ).fetchall()


def section(conn: Conn, section_id: int, *, for_update: bool = False) -> dict | None:
    row = conn.execute(
        sql.SQL("SELECT {} FROM code_sections WHERE id = %s {}").format(
            sql.SQL(", ").join(map(sql.Identifier, SECTION_COLS)),
            sql.SQL("FOR UPDATE" if for_update else ""),
        ),
        (section_id,),
    ).fetchone()
    return {column: row[column] for column in SECTION_COLS} if row else None


def section_exists(conn: Conn, section_id: int, *, for_share: bool = False) -> bool:
    query = sql.SQL("SELECT 1 FROM code_sections WHERE id = %s{}").format(sql.SQL(" FOR SHARE" if for_share else ""))
    return conn.execute(query, (section_id,)).fetchone() is not None


def section_with_chapter(conn: Conn, section_id: int) -> Row | None:
    """What a PDF of one section shows, with the name of its chapter."""
    return conn.execute(
        "SELECT s.section_number, s.title, s.body, s.ordinance_ref, s.effective_date, "
        "       s.source_pdf_url, s.object_key, c.code_prefix, c.title AS chapter_title, s.chapter_id "
        "FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE s.id = %s",
        (section_id,),
    ).fetchone()


def published_flags(conn: Conn, section_id: int) -> Row | None:
    """Whether the section, and its chapter, are marked as published."""
    return conn.execute(
        "SELECT s.is_published, c.is_published AS chapter_published "
        "FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE s.id = %s",
        (section_id,),
    ).fetchone()


def place_of_section(conn: Conn, section_id: int) -> Row | None:
    return conn.execute("SELECT chapter_id, parent_id FROM code_sections WHERE id = %s", (section_id,)).fetchone()


def descendants(conn: Conn, section_id: int, include_drafts: bool) -> list[Row]:
    """Everything under a section. Stops at 32 levels, and when sections are nested in a circle."""
    return conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id, parent_id, section_number, title, body, ordinance_ref, effective_date, sort_order, 1 AS depth, ARRAY[id] AS path "
        "  FROM code_sections WHERE parent_id = %s AND (is_published = TRUE OR %s) "
        "  UNION ALL "
        "  SELECT cs.id, cs.parent_id, cs.section_number, cs.title, cs.body, cs.ordinance_ref, cs.effective_date, cs.sort_order, sub.depth + 1, sub.path || cs.id "
        "  FROM code_sections cs JOIN sub ON cs.parent_id = sub.id "
        "  WHERE (cs.is_published = TRUE OR %s) AND NOT (cs.id = ANY(sub.path)) AND sub.depth < 32"
        ") SELECT id, parent_id, section_number, title, body, ordinance_ref, effective_date, depth "
        "FROM sub ORDER BY sort_order, section_number, id",
        (section_id, include_drafts, include_drafts),
    ).fetchall()


def stored_pdf_keys(conn: Conn) -> dict[int, str]:
    rows = conn.execute("SELECT id, object_key FROM code_sections WHERE object_key <> ''").fetchall()
    return {r["id"]: r["object_key"] for r in rows}


# ------------------------------------------------------------------ looking sections up
# Without `include_drafts`, these find only what the public may see.

_FOUND_FROM = sql.SQL(
    "FROM code_sections s "
    "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
    "LEFT JOIN code_sections p ON p.id = s.parent_id "
)
_FOUND = sql.SQL(
    "SELECT s.section_number, s.title, s.body, c.title AS chapter, "
    "p.section_number AS parent_number, p.title AS parent_title "
)


def _visible(include_drafts: bool) -> tuple[sql.SQL, sql.SQL]:
    """What goes before the query, and the condition on `s`."""
    if include_drafts:
        return sql.SQL(""), sql.SQL("TRUE")
    return sql.SQL(VISIBLE_SECTIONS_CTE), sql.SQL("s.id IN (SELECT id FROM vis)")


def _any_term(terms: list[str]) -> tuple[sql.Composable, list[str]]:
    """The condition that a term is in the number, title or text. Hyphens are ignored (nonconforming, non-conforming)."""
    one = sql.SQL(
        "(REPLACE(s.section_number, '-', '') ILIKE %s OR REPLACE(s.title, '-', '') ILIKE %s OR REPLACE(s.body, '-', '') ILIKE %s)"
    )
    return sql.SQL(" OR ").join([one] * len(terms)), [like for t in terms for like in [containing(t.replace("-", ""))] * 3]


def first_sections(conn: Conn, *, include_drafts: bool, limit: int) -> list[Row]:
    before, visible = _visible(include_drafts)
    query = sql.SQL("{}{}{}WHERE {} ORDER BY s.sort_order ASC, s.id ASC LIMIT %s").format(
        before, _FOUND, _FOUND_FROM, visible
    )
    return conn.execute(query, (limit,)).fetchall()


def best_matches(conn: Conn, terms: list[str], *, include_drafts: bool, limit: int) -> list[Row]:
    """Sections with any of the terms. One in the number counts for more than one in the title, and that more than one in the text."""
    before, visible = _visible(include_drafts)
    matches, params = _any_term(terms)
    score = sql.SQL(" + ").join([sql.SQL(
        "(CASE WHEN REPLACE(s.section_number, '-', '') ILIKE %s THEN 5 "
        "WHEN REPLACE(s.title, '-', '') ILIKE %s THEN 3 "
        "WHEN REPLACE(s.body, '-', '') ILIKE %s THEN 1 ELSE 0 END)"
    )] * len(terms))
    query = sql.SQL(
        "{}SELECT s.section_number, s.title, s.body, c.title AS chapter, "
        "p.section_number AS parent_number, p.title AS parent_title, ({}) AS score "
        "{}WHERE ({}) AND {} ORDER BY score DESC, s.sort_order ASC, s.id ASC LIMIT %s"
    ).format(before, score, _FOUND_FROM, matches, visible)
    return conn.execute(query, (*params, *params, limit)).fetchall()


def matching_titles(conn: Conn, terms: list[str], *, include_drafts: bool, limit: int) -> list[Row]:
    """Number, title and chapter of the sections with any of the terms, in the order of the code."""
    before, visible = _visible(include_drafts)
    matches, params = _any_term(terms)
    query = sql.SQL(
        "{}SELECT s.section_number, s.title, c.title AS chapter "
        "FROM code_sections s LEFT JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE ({}) AND {} ORDER BY s.sort_order ASC, s.id ASC LIMIT %s"
    ).format(before, matches, visible)
    return conn.execute(query, (*params, limit)).fetchall()


def section_by_number(conn: Conn, number: str, *, include_drafts: bool) -> Row | None:
    """The section with this number, or else the first one whose number contains it."""
    before, visible = _visible(include_drafts)
    find = sql.SQL("{}{}{}WHERE s.section_number {} AND {}{}")
    parts = (before, _FOUND, _FOUND_FROM)
    exact = conn.execute(find.format(*parts, sql.SQL("= %s"), visible, sql.SQL("")), (number,)).fetchone()
    return exact or conn.execute(
        find.format(*parts, sql.SQL("ILIKE %s"), visible, sql.SQL(" ORDER BY s.id ASC LIMIT 1")), (containing(number),)
    ).fetchone()


# ------------------------------------------------------------------ changing sections


def insert_section(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "code_sections", values, returning="id, updated_at")


def update_section(conn: Conn, section_id: int, changes: dict) -> None:
    update_row(conn, "code_sections", {**changes, "updated_at": NOW}, {"id": section_id})


def insert_revision(conn: Conn, values: dict) -> None:
    insert_row(conn, "code_revisions", values)


def insert_publishing_revisions(conn: Conn, section_ids: list[int], *, publish: bool, by: str) -> None:
    """Call it before the change: only the sections that will change get a line in their history."""
    conn.execute(
        "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, edited_by) "
        "SELECT id, ordinance_ref, effective_date, %s, %s FROM code_sections "
        "WHERE id = ANY(%s) AND is_published IS DISTINCT FROM %s",
        ("Published" if publish else "Unpublished", by, section_ids, publish),
    )


def lock_section(conn: Conn, section_id: int) -> int | None:
    """Lock the section. Returns its chapter, or None when there is no such section."""
    row = conn.execute("SELECT chapter_id FROM code_sections WHERE id = %s FOR UPDATE", (section_id,)).fetchone()
    return row["chapter_id"] if row else None


def lock_sections_in_chapter(conn: Conn, chapter_id: int) -> list[Row]:
    return conn.execute("SELECT id, object_key FROM code_sections WHERE chapter_id = %s FOR UPDATE", (chapter_id,)).fetchall()


def section_and_descendants(conn: Conn, section_id: int) -> list[Row]:
    return conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id, object_key FROM code_sections WHERE id = %s "
        "  UNION ALL "
        "  SELECT cs.id, cs.object_key FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
        ") SELECT id, object_key FROM sub",
        (section_id,),
    ).fetchall()


def delete_section(conn: Conn, section_id: int) -> Row:
    return returned_row(conn.execute("DELETE FROM code_sections WHERE id = %s RETURNING id, section_number, title", (section_id,)))


# ------------------------------------------------------------------ for other modules


def cited_sections(conn: Conn, section_ids: list[int]) -> dict[int, CitedSection]:
    """Those of the sections that exist, published or not."""
    rows = conn.execute(
        "SELECT s.id, s.section_number, s.title, s.summary, c.code_prefix, c.title AS chapter_title "
        "FROM code_sections s LEFT JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE s.id = ANY(%s)",
        (section_ids,),
    ).fetchall()
    return {
        r["id"]: CitedSection(
            id=r["id"],
            section_number=r["section_number"] or "",
            title=r["title"] or "",
            summary=r["summary"] or "",
            chapter_number=r["code_prefix"] or "",
            chapter_title=r["chapter_title"] or "",
        )
        for r in rows
    }


def published_sections(conn: Conn) -> list[tuple[str, str]]:
    """The number and title of each section the public may see."""
    if not returned_row(conn.execute("SELECT to_regclass('code_sections')"))[0]:
        return []
    rows = conn.execute(
        f"{VISIBLE_SECTIONS_CTE}"
        "SELECT section_number, title FROM vis WHERE TRIM(section_number) <> '' ORDER BY sort_order, id"
    ).fetchall()
    return [(r["section_number"], r["title"]) for r in rows]


CODE_CITATIONS = CodeCitations(sections=cited_sections, published=published_sections)


def sections_without_text(conn: Conn, section_ids: list[int]) -> list[Row]:
    """Which of these have nothing to read: no text, no PDF and nothing under them. A heading, such as an article, may."""
    return conn.execute(
        "SELECT s.id, s.section_number FROM code_sections s "
        "WHERE s.id = ANY(%s) AND s.node_type = 'section' AND s.body !~ '\\S' AND s.object_key = '' AND s.source_pdf_url = '' "
        "AND NOT EXISTS (SELECT 1 FROM code_sections c WHERE c.parent_id = s.id) ORDER BY s.sort_order, s.id",
        (section_ids,),
    ).fetchall()
