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


"""Which code sections the public may see."""

# City Code sections the public may see: published, in a published chapter, with every parent published.
VISIBLE_SECTIONS_CTE = (
    "WITH RECURSIVE vis AS ("
    "  SELECT s.id, s.section_number, s.title, s.body, s.sort_order, ARRAY[s.id] AS path "
    "  FROM code_sections s "
    "  JOIN code_chapters c ON c.id = s.chapter_id "
    "  WHERE s.is_published = TRUE AND c.is_published = TRUE AND s.parent_id IS NULL "
    "  UNION ALL "
    "  SELECT cs.id, cs.section_number, cs.title, cs.body, cs.sort_order, vis.path || cs.id "
    "  FROM code_sections cs "
    "  JOIN vis ON cs.parent_id = vis.id "
    "  WHERE cs.is_published = TRUE AND NOT (cs.id = ANY(vis.path))"
    ") "
)
