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

"""Markdown files attached to an agenda, as its packet shows them."""
import time

import pytest

from app.modules.agendas.agenda_pdf.markdown_html import render_markdown_body_html


def shown(text: str) -> str:
    return render_markdown_body_html(text.encode())


@pytest.mark.parametrize("piece", ["# a" + " " * 200_000 + "b", "[" * 200_000, "[a](" * 50_000, "`a` " * 50_000, "[a](http://b.example) " * 10_000])
def test_a_long_line_is_drawn_at_once(piece):
    """Anybody can open the packet of a published agenda, which draws its files."""
    started = time.perf_counter()
    assert shown(piece)
    assert time.perf_counter() - started < 1


@pytest.mark.parametrize("line, html", [
    ("# Budget", "<h2>Budget</h2>"),
    ("#   Budget ##  ", "<h2>Budget</h2>"),
    ("# #", "<h2>#</h2>"),
    ("#Budget", "<p>#Budget</p>"),
    ("[the plan](https://example.com/Plan_(2026))", '<p><a href="https://example.com/Plan_(2026)">the plan</a></p>'),
    ("[`main.c`](https://example.com)", '<p><a href="https://example.com"><code>main.c</code></a></p>'),
    ("[see [plan](https://example.com)", '<p>[see <a href="https://example.com">plan</a></p>'),
])
def test_headings_and_links(line, html):
    assert shown(line) == html


def test_a_file_cannot_put_one_link_inside_the_address_of_another():
    html = shown("[a](http://a.example/\x001\x00) [b](http://b.example/)")
    assert html == '<p><a href="http://a.example/\ufffd1\ufffd">a</a> <a href="http://b.example/">b</a></p>'
    assert shown("[a](http://a.example/`b`)") == "<p>[a](http://a.example/<code>b</code>)</p>"
