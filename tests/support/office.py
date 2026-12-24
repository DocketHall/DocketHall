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

"""Small Word, Excel and PowerPoint files, written part by part."""
import io
import zipfile

from openpyxl import Workbook

_MAIN = "http://schemas.openxmlformats.org"
_DOC = f"{_MAIN}/officeDocument/2006/relationships"
_REL = f'xmlns="{_MAIN}/package/2006/relationships"'
_NAMES = f'xmlns:a="{_MAIN}/drawingml/2006/main" xmlns:p="{_MAIN}/presentationml/2006/main" xmlns:r="{_DOC}"'
CHART = f"{_MAIN}/drawingml/2006/chart"


def archive(parts: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content)
    return out.getvalue()


def properties(title: str) -> str:
    return (
        f'<cp:coreProperties xmlns:cp="{_MAIN}/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:title>{title}</dc:title><dc:language>en-US</dc:language></cp:coreProperties>"
    )


def slide(title: str, more: str = "") -> str:
    heading = (
        '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
        f"<p:txBody><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp>"
    )
    return f"<p:sld {_NAMES}><p:cSld><p:spTree>{heading if title else ''}{more}</p:spTree></p:cSld></p:sld>"


def graphic(kind: str, inside: str = "", description: str = "") -> str:
    """A chart or diagram on a slide. ``kind`` is the last word of its type's address."""
    return (
        f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="3" name="Graphic 1" descr="{description}"/></p:nvGraphicFramePr>'
        f'<a:graphic><a:graphicData uri="{_MAIN}/drawingml/2006/{kind}">{inside}</a:graphicData></a:graphic></p:graphicFrame>'
    )


def chart_frame(relation: str = "rId1", description: str = "") -> str:
    return graphic("chart", f'<c:chart xmlns:c="{CHART}" r:id="{relation}"/>', description)


def relationships(targets: dict) -> str:
    return f"<Relationships {_REL}>" + "".join(f'<Relationship Id="{i}" Target="{t}"/>' for i, t in targets.items()) + "</Relationships>"


def deck(slides: list[str], *, order: list[int] | None = None, title: str = "Park plan", extra: dict | None = None) -> bytes:
    """A presentation. ``order`` lists the numbers of the slide files as they are shown."""
    order = order or list(range(1, len(slides) + 1))
    shown = "".join(f'<p:sldId id="{255 + n}" r:id="s{n}"/>' for n in order)
    return archive({
        "docProps/core.xml": properties(title),
        "ppt/presentation.xml": f"<p:presentation {_NAMES}><p:sldIdLst>{shown}</p:sldIdLst></p:presentation>",
        "ppt/_rels/presentation.xml.rels": relationships({f"s{n}": f"slides/slide{n}.xml" for n in order}),
        **{f"ppt/slides/slide{n}.xml": xml for n, xml in enumerate(slides, 1)},
        **(extra or {}),
    })


def word(title: str = "Park plan") -> bytes:
    names = f'xmlns:w="{_MAIN}/wordprocessingml/2006/main"'
    return archive({
        "docProps/core.xml": properties(title),
        "word/document.xml": f"<w:document {names}><w:body><w:p><w:r><w:t>Plan</w:t></w:r></w:p></w:body></w:document>",
    })


def workbook(title: str = "Park plan") -> bytes:
    book, out = Workbook(), io.BytesIO()
    book.properties.title = title or None
    book.active.append(["Park", "Cost"])
    book.save(out)
    return out.getvalue()
