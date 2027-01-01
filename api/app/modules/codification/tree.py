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

"""The City Code as a tree: chapters, the sections in them, and the sections under those."""
from __future__ import annotations

from ...values.dates import day_text
from ...db.rows import Conn, Row
from ...text.search_words import has_every_word
from . import queries
from .pictures import neutralise_placeholder_alts

_DESCENDANT_FIELDS = ("section_number", "title", "body", "ordinance_ref", "effective_date", "depth", "id")


def _section_node(row: Row, published_only: bool) -> dict:
    return {
        "id": row["id"],
        "chapter_id": row["chapter_id"],
        "parent_id": row["parent_id"],
        "node_type": row["node_type"] or "section",
        "section_number": row["section_number"],
        "article": row["article"] or "",
        "title": row["title"],
        "summary": row["summary"],
        "body": neutralise_placeholder_alts(row["body"]) if published_only else row["body"],
        "ordinance_ref": row["ordinance_ref"],
        "effective_date": day_text(row["effective_date"]),
        "source_pdf_url": row["source_pdf_url"],
        "has_uploaded_pdf": bool(row["object_key"]),
        "sort_order": row["sort_order"],
        "is_published": bool(row["is_published"]),
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "parent_pdf_section_id": None,
        "descendant_count": 0,
        "children": [],
    }


def _nest(nodes: list[dict]) -> dict[int, list[dict]]:
    """Put each section under its parent. Returns the top sections of each chapter."""
    by_id = {node["id"]: node for node in nodes}
    top: dict[int, list[dict]] = {}
    for node in nodes:
        parent = node["parent_id"]
        if parent is None:
            top.setdefault(node["chapter_id"], []).append(node)
        elif parent in by_id:
            by_id[parent]["children"].append(node)
        # Orphaned children whose parent is unpublished are intentionally excluded
    return top


def _add_inherited(node: dict, inherited_pdf_id: int | None) -> int:
    """Note the nearest section above that has a PDF, and count the sections below. Returns that count."""
    own_pdf = node["has_uploaded_pdf"] or bool((node["source_pdf_url"] or "").strip())
    if not own_pdf and inherited_pdf_id is not None:
        node["parent_pdf_section_id"] = inherited_pdf_id
    next_pdf_id = node["id"] if own_pdf else inherited_pdf_id
    node["descendant_count"] = len(node["children"]) + sum(_add_inherited(child, next_pdf_id) for child in node["children"])
    return node["descendant_count"]


def _matching(nodes: list[dict], typed: str) -> list[dict]:
    """The sections that have each typed word, and the ones above them."""
    kept = []
    for node in nodes:
        hay = (
            f"{node['section_number']} {node['article']} {node['title']} "
            f"{node['summary']} {node['body']} {node['ordinance_ref']}"
        )
        matched = has_every_word(hay, typed)
        children = _matching(node["children"], typed)
        if matched or children:
            kept.append({**node, "matched": matched, "children": children})
    return kept


def load_tree(conn: Conn, published_only: bool, q: str = "") -> list[dict]:
    chapters = queries.chapters(conn, published_only)
    top = _nest([_section_node(row, published_only) for row in queries.sections(conn, published_only)])
    typed = q.strip()
    out = []
    for c in chapters:
        sections = top.get(c["id"], [])
        for node in sections:
            _add_inherited(node, None)
        if typed:
            sections = _matching(sections, typed)
            if not sections and not has_every_word(f"{c['code_prefix']} {c['title']}", typed):
                continue
        out.append({
            "id": c["id"],
            "code_prefix": c["code_prefix"],
            "title": c["title"],
            "description": c["description"],
            "sort_order": c["sort_order"],
            "is_published": bool(c["is_published"]),
            "sections": sections,
        })
    return out


def descendants_in_reading_order(conn: Conn, section_id: int, include_drafts: bool) -> list[tuple]:
    """Descendants of a section: each section is followed by its own children."""
    by_parent: dict[int, list[Row]] = {}
    for row in queries.descendants(conn, section_id, include_drafts):
        by_parent.setdefault(row["parent_id"], []).append(row)
    out: list[tuple] = []
    stack = list(reversed(by_parent.get(section_id, [])))
    while stack:
        row = stack.pop()
        out.append(tuple(row[column] for column in _DESCENDANT_FIELDS))
        stack.extend(reversed(by_parent.pop(row["id"], [])))
    return out
