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

"""What the PDF accessibility tools need to know about the PDFs of code sections."""
from ...registry.module_parts import StoredPdfKind, StoredPdfTable
from ...db.rows import Conn


def _is_section_public(conn: Conn, section_id: int) -> bool:
    """Whether the section, everything above it and its chapter are published."""
    row = conn.execute(
        "WITH RECURSIVE anc AS ("
        "  SELECT id, parent_id, chapter_id, is_published FROM code_sections WHERE id = %s "
        "  UNION ALL "
        "  SELECT p.id, p.parent_id, p.chapter_id, p.is_published "
        "  FROM code_sections p JOIN anc ON anc.parent_id = p.id"
        ") "
        "SELECT 1 FROM anc "
        "JOIN code_chapters c ON c.id = anc.chapter_id "
        "WHERE EXISTS (SELECT 1 FROM anc) "
        "  AND NOT EXISTS (SELECT 1 FROM anc WHERE is_published = FALSE) "
        "  AND c.is_published = TRUE "
        "LIMIT 1",
        (section_id,),
    ).fetchone()
    return row is not None


# A heading that says the section is repealed: "Repealed.", "Dog licenses (repealed)", "Fees. Repealed by Ord. 5".
# "Repealed ordinances not revived" is current law.
REPEALED_TITLE = r"(^\W*|[;:.(–—]\s*|\[\s*|\s-\s*)repealed(\s*$|\s*[.;:,)\]]|\s+(by|effective|on)\y)"


def _why_never_exempt(conn: Conn, section_id: int) -> str:
    if conn.execute("SELECT 1 FROM code_sections WHERE id = %s AND title ~* %s", (section_id, REPEALED_TITLE)).fetchone():
        return ""
    return (
        "This section is part of the current city code, so it cannot be exempt. Only repealed text can be. "
        "The title of a repealed section says so, for example “Dog licenses (repealed)”."
    )


STORED_PDFS = (
    StoredPdfKind(
        "codification", "codification", "codification.manage", "City Code", position=30,
        stored_in=StoredPdfTable(
            "code_sections", "object_key",
            title_sql="'§' || section_number || ' — ' || title",
            filename_sql="COALESCE(NULLIF(section_number, ''), 'code') || '.pdf'",
            added_sql="(SELECT min(r.created_at) FROM code_revisions r WHERE r.section_id = code_sections.id)",
            stored_column="file_stored_at",
        ),
        public_url=lambda _conn, section_id: f"/api/codification/sections/{section_id}/pdf",
        is_public=_is_section_public,
        never_exempt=_why_never_exempt,
    ),
)
