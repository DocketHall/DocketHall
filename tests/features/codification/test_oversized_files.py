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

"""Stored PDFs and pictures that are too big are not sent out or drawn into a PDF."""

import io

import pytest
from PIL import Image

from tests.support.backup import attach_pdf, make_section
from tests.support.payments import ok


@pytest.fixture()
def picture(admin_client):
    """The address of a stored picture, 40 wide and 20 high."""
    out = io.BytesIO()
    Image.new("RGB", (40, 20)).save(out, format="PNG")
    section = make_section(admin_client)
    return ok(admin_client.post(f"/api/codification/sections/{section}/images", files={"file": ("a.png", out.getvalue(), "image/png")}))["url"]


def test_a_section_pdf_over_the_limit_is_not_sent(admin_client, anon_client, monkeypatch):
    from app.modules.codification import code_pdfs

    section = make_section(admin_client)
    attach_pdf(section)
    url = f"/api/codification/sections/{section}/pdf"
    assert anon_client.get(url).status_code == 200
    monkeypatch.setattr(code_pdfs, "MAX_CODE_PDF_BYTES", 10)
    assert anon_client.get(url).status_code == 413


def test_a_picture_over_the_limit_is_not_sent(anon_client, monkeypatch, picture):
    from app.modules.codification import pictures

    assert pictures.MAX_PICTURE_BYTES == 10 * 1024 * 1024
    assert anon_client.get(picture).status_code == 200
    monkeypatch.setattr(pictures, "MAX_PICTURE_BYTES", 10)
    assert anon_client.get(picture).status_code == 404


@pytest.mark.parametrize(("limit", "drawn"), [
    ({}, True), ({"MAX_IMAGE_DIMENSION": 40, "MAX_IMAGE_PIXELS": 800}, True),
    ({"MAX_IMAGE_DIMENSION": 39}, False), ({"MAX_IMAGE_PIXELS": 799}, False), ({"MAX_PICTURE_BYTES": 10}, False),
])
def test_a_huge_picture_is_named_in_the_pdf_instead_of_drawn(monkeypatch, picture, limit, drawn):
    from app.modules.codification import pictures
    from app.modules.codification.body_html import code_body_html

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)  # the app changes it for the whole process
    for name, value in limit.items():
        monkeypatch.setattr(pictures, name, value)
    html = "".join(code_body_html(f"![Map of the park]({picture})"))
    assert ("<img" in html, "[Figure: Map of the park]" in html) == (drawn, not drawn)


def test_a_tall_picture_counts_as_huge_too(admin_client, monkeypatch):
    from app.modules.codification import pictures
    from app.modules.codification.body_html import code_body_html

    out = io.BytesIO()
    Image.new("RGB", (20, 40)).save(out, format="PNG")
    section = make_section(admin_client)
    url = ok(admin_client.post(f"/api/codification/sections/{section}/images", files={"file": ("a.png", out.getvalue(), "image/png")}))["url"]
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)
    monkeypatch.setattr(pictures, "MAX_IMAGE_DIMENSION", 39)
    assert "<img" not in "".join(code_body_html(f"![Map]({url})"))
