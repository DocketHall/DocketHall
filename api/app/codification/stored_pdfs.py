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
from ..registry import StoredPdfKind
from ..rows import Conn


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


STORED_PDFS = [StoredPdfKind("codification", "codification", is_public=_is_section_public)]
