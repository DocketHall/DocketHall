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

"""One entry of the chapter and section tree that a PDF is read into."""


def book_node(number: str, node_type: str, article: str, title: str) -> dict:
    """A chapter entry with nothing in it yet."""
    return {
        "section_number": number,
        "node_type": node_type,
        "article": article,
        "title": title,
        "summary": "",
        "body": "",
        "ordinance_ref": "",
        "effective_date": "",
        "subsection_count": 0,
        "children": [],
    }
