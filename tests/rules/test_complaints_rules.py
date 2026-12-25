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


"""A rule about complaint source files that no request can show."""

import ast

import pytest

from tests.support.paths import REPO


@pytest.mark.parametrize("function", ["check_sender", "_check_reader"])
def test_tokens_and_numbers_are_compared_in_constant_time(function):
    """An ordinary comparison ends at the first wrong letter, and its duration tells how much of a guess is right."""
    source = (REPO / "api" / "app" / "modules" / "complaints" / "documents.py").read_text(encoding="utf-8")
    node = next(n for n in ast.parse(source).body if getattr(n, "name", "") == function)
    body = ast.get_source_segment(source, node) or ""
    assert "constant_time_equal(" in body or "hmac.compare_digest(" in body
