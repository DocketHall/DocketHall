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


"""Packets and web versions leave out what the author of an Office file hid."""

import io
import zipfile

import openpyxl
from app.modules.agendas.agenda_pdf import doc_renderers

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
P = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
)


def archive(parts):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for name, text in parts.items():
            zf.writestr(name, text)
    return out.getvalue()


def test_hidden_sheets_rows_and_columns_are_left_out():
    book = openpyxl.Workbook()
    sheet = book.active
    for row in (["Name", "Salary", "Title"], ["Ann", "SECRET1", "Clerk"], ["SECRET2", "2", "Chief"], ["Bo", "3", "Mayor"]):
        sheet.append(row)
    sheet.column_dimensions["B"].hidden = True
    sheet.row_dimensions[3].hidden = True
    for state in ("hidden", "veryHidden"):
        extra = book.create_sheet(f"SECRET {state}")
        extra["A1"] = "SECRET3"
        extra.sheet_state = state
    out = io.BytesIO()
    book.save(out)
    html = doc_renderers.render_xlsx_body_html(out.getvalue())
    assert "SECRET" not in html and "Salary" not in html
    assert all(word in html for word in ("Name", "Title", "Ann", "Clerk", "Bo", "Mayor"))


def test_hidden_word_text_is_left_out():
    hidden = "<w:rPr><w:vanish/></w:rPr>"
    styles = (
        f'<w:styles {W}><w:style w:type="character" w:styleId="Quiet"><w:name w:val="Quiet"/>{hidden}</w:style>'
        f'<w:style w:type="paragraph" w:styleId="Note"><w:name w:val="Note"/>{hidden}</w:style>'
        '<w:style w:type="paragraph" w:styleId="Child"><w:name w:val="Child"/><w:basedOn w:val="Note"/></w:style></w:styles>'
    )
    body = (
        f"<w:p><w:r><w:t>Shown1</w:t></w:r><w:r>{hidden}<w:t>SECRET1</w:t></w:r>"
        '<w:r><w:rPr><w:rStyle w:val="Quiet"/></w:rPr><w:t>SECRET2</w:t></w:r>'
        '<w:r><w:rPr><w:vanish w:val="0"/></w:rPr><w:t>Shown2</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Child"/></w:pPr><w:r><w:t>SECRET3</w:t></w:r></w:p>'
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Shown3</w:t></w:r></w:p></w:tc></w:tr>"
        "<w:tr><w:trPr><w:hidden/></w:trPr><w:tc><w:p><w:r><w:t>SECRET4</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )
    notes = (
        f'<w:footnotes {W}><w:footnote w:id="1"><w:p><w:r><w:t>Shown4</w:t></w:r><w:r>{hidden}<w:t>SECRET5</w:t></w:r>'
        "</w:p></w:footnote></w:footnotes>"
    )
    html = doc_renderers.render_docx_body_html(archive({
        "word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>",
        "word/styles.xml": styles, "word/footnotes.xml": notes,
    }))
    assert "SECRET" not in html
    assert all(f"Shown{n}" in html for n in range(1, 5))


def test_hidden_slides_and_shapes_are_left_out():
    def shape(text, attrs=""):
        return (
            f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Box" {attrs}/><p:nvPr/></p:nvSpPr>'
            f"<p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>"
        )

    def slide(shapes, attrs=""):
        return f"<p:sld {P} {attrs}><p:cSld><p:spTree>{shapes}</p:spTree></p:cSld></p:sld>"

    html = doc_renderers.render_pptx_body_html(archive({
        "ppt/slides/slide1.xml": slide(shape("Shown1") + shape("SECRET1", 'hidden="1"')),
        "ppt/slides/slide2.xml": slide(shape("SECRET2"), 'show="0"'),
        "ppt/slides/slide3.xml": slide(shape("Shown3")),
    }))
    assert "SECRET" not in html and "Slide 2" not in html
    assert "Shown1" in html and "Slide 3" in html and "Shown3" in html
