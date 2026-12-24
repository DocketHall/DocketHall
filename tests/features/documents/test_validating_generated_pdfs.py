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
"""The script that checks generated PDFs in CI finds what it says it does."""

import base64
import io

from PIL import Image
import pymupdf
import pytest

from app.pdf.ua import render_pdf_ua

SENTENCE = "The council will consider the contract for snow removal at its next meeting."


@pytest.fixture()
def issues(tmp_path):
    from validate_pdf_ua_tree import validate_pdf

    def of(pdf: bytes, **options) -> str:
        path = tmp_path / "sample.pdf"
        path.write_bytes(pdf)
        return " | ".join(validate_pdf(path, **{"use_verapdf": False, **options})["issues"])

    return of


def page(body: str = "", title: str = "Snow removal") -> bytes:
    return render_pdf_ua(title, f"<h1>Snow</h1><p>{SENTENCE}</p>{body}")


def test_a_title_or_description_must_say_something(issues):
    out = io.BytesIO()
    Image.new("RGB", (20, 20), "navy").save(out, format="PNG")
    picture = f'<img alt="%s" src="data:image/png;base64,{base64.b64encode(out.getvalue()).decode()}"/>'
    assert issues(page(picture % "Map of the plow routes")) == ""
    assert "1 figure(s)" in issues(page(picture % "image"))
    assert "template name" in issues(page(title="Water Report Template"))


def test_only_a_table_of_one_row_may_go_without_headers(issues):
    row = "<tr><td>One</td><td>Two</td></tr>"
    assert issues(page(f"<table>{row}</table>")) == ""
    assert "1 table(s) missing TH" in issues(page(f"<table>{row * 2}</table>"))


def test_text_and_a_used_tag_tree_are_needed(issues):
    with pymupdf.open(stream=page(), filetype="pdf") as doc:
        tree = doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[1]
        doc.xref_set_key(int(tree.split()[0]), "K", "[]")
        assert "tag tree is empty" in issues(doc.tobytes())
    with pymupdf.open(stream=page(), filetype="pdf") as doc:
        [xref] = doc[0].get_contents()
        doc.update_stream(xref, b" ")
        assert "No selectable text" in issues(doc.tobytes())


def test_a_missing_or_failing_verapdf_is_an_issue(issues, monkeypatch, tmp_path):
    import validate_pdf_ua_tree as script

    monkeypatch.setattr(script, "IMAGE_VERAPDF", str(tmp_path / "none"))
    monkeypatch.setenv("VERAPDF_BIN", "")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert "veraPDF was not found" in issues(page(), use_verapdf=True)

    program = tmp_path / "verapdf"
    program.write_text(
        "#!/bin/sh\necho '{\"report\": {\"jobs\": [{\"validationResult\": "
        "[{\"compliant\": false, \"details\": {\"failedRules\": 3}}]}]}}'\n"
    )
    program.chmod(0o755)
    monkeypatch.setattr(script, "IMAGE_VERAPDF", str(program))
    assert "failed (3 rule(s))" in issues(page(), use_verapdf=True)
