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

"""A list says when rows were left out of it."""

from fastapi import Response

from app.answers.paging import cut_page


def test_a_cut_list_says_where_the_next_page_starts():
    response = Response()
    assert cut_page(response, [1, 2, 3], limit=2, offset=4) == [1, 2]
    assert response.headers["X-Has-More"] == "true"
    assert response.headers["X-Next-Offset"] == "6"


def test_a_whole_list_says_there_is_no_more():
    response = Response()
    assert cut_page(response, [1, 2], limit=2, offset=0) == [1, 2]
    assert response.headers["X-Has-More"] == "false"
    assert "X-Next-Offset" not in response.headers
