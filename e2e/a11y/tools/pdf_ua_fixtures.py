"""Made-up agenda, attachments, code book and certificate for exercising the real PDF builders.

Used by e2e/a11y/tools/generate_pdf_ua_samples.py and tests/features/documents/test_tagging.py.
"""
from __future__ import annotations

import io
import json
import zipfile

from openpyxl import Workbook
from PIL import Image

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

DOCX_IMAGE_ALT = "Site plan showing a setback of 12 feet from Lake Street"
PPTX_IMAGE_ALT = "Photo of the flooded culvert on Oak Road"
AGENDA_IMAGE_ALT = "Map of the proposed trail from City Hall to the lake"


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), "#2563eb").save(buf, format="PNG")
    return buf.getvalue()


def jpg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), "#2563eb").save(buf, format="JPEG")
    return buf.getvalue()


def _zip(members: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _rels(*entries: tuple[str, str]) -> str:
    body = "".join(f'<Relationship Id="{i}" Type="t" Target="{t}"/>' for i, t in entries)
    return f'<Relationships xmlns="{_REL}">{body}</Relationships>'


def docx_bytes() -> bytes:
    """Two heading levels, a bulleted and a numbered list, a table and an image with alt text."""
    def para(text: str, style: str = "", num: str = "") -> str:
        props = f'<w:pStyle w:val="{style}"/>' if style else ""
        if num:
            props += f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num}"/></w:numPr>'
        return f"<w:p><w:pPr>{props}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>"

    def row(*cells: str) -> str:
        return "<w:tr>" + "".join(f"<w:tc>{para(c)}</w:tc>" for c in cells) + "</w:tr>"

    image = (
        f'<w:p><w:r><w:drawing><wp:inline><wp:docPr id="1" name="Picture 1" descr="{DOCX_IMAGE_ALT}"/>'
        '<a:graphic><a:graphicData><a:blip r:embed="rId1"/></a:graphicData></a:graphic>'
        "</wp:inline></w:drawing></w:r></w:p>"
    )
    body = (
        para("Staff Report", "Heading1")
        + para("Background", "Heading2")
        + para("The applicant asks for a variance.")
        + para("Lake Street frontage", num="1")
        + para("First condition", num="2")
        + para("Second condition", num="2")
        + f"<w:tbl>{row('Fee', 'Amount')}{row('Permit', '$100')}{row('Appeal', '$125')}</w:tbl>"
        + image
    )
    document = f'<w:document xmlns:w="{_W}" xmlns:r="{_R}" xmlns:a="{_A}" xmlns:wp="{_WP}"><w:body>{body}</w:body></w:document>'
    levels = "".join(
        f'<w:abstractNum w:abstractNumId="{i}"><w:lvl w:ilvl="0"><w:numFmt w:val="{fmt}"/>'
        f'<w:lvlText w:val="{text}"/></w:lvl></w:abstractNum>'
        for i, (fmt, text) in enumerate((("bullet", "•"), ("lowerLetter", "(%1)")), start=1)
    )
    nums = "".join(f'<w:num w:numId="{i}"><w:abstractNumId w:val="{i}"/></w:num>' for i in (1, 2))
    return _zip({
        "word/document.xml": document,
        "word/numbering.xml": f'<w:numbering xmlns:w="{_W}">{levels}{nums}</w:numbering>',
        "word/_rels/document.xml.rels": _rels(("rId1", "media/image1.png")),
        "word/media/image1.png": png_bytes(),
    })


def pptx_bytes() -> bytes:
    def shape(text: str, ph: str) -> str:
        return (
            f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="{ph}"/></p:nvPr></p:nvSpPr>'
            f"<p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>"
        )

    picture = (
        f'<p:pic><p:nvPicPr><p:cNvPr id="3" name="Picture" descr="{PPTX_IMAGE_ALT}"/></p:nvPicPr>'
        '<p:blipFill><a:blip r:embed="rId1"/></p:blipFill></p:pic>'
    )
    slide = (
        f'<p:sld xmlns:p="{_P}" xmlns:a="{_A}" xmlns:r="{_R}"><p:cSld><p:spTree>'
        f'{shape("Drainage project", "title")}{shape("Replace the culvert", "body")}{picture}'
        "</p:spTree></p:cSld></p:sld>"
    )
    return _zip({
        "ppt/slides/slide1.xml": slide,
        "ppt/slides/_rels/slide1.xml.rels": _rels(("rId1", "../media/image1.png")),
        "ppt/media/image1.png": png_bytes(),
    })


_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
CHART_DESCRIPTION = "Bar chart: water use rose from 40 to 55 million gallons between 2025 and 2026"


def _chart_xml() -> str:
    def text(value: str) -> str:
        return f"<c:title><c:tx><c:rich><a:p><a:r><a:t>{value}</a:t></a:r></a:p></c:rich></c:tx></c:title>"

    def cache(tag: str, *values: str) -> str:
        points = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values))
        return f"<c:{tag}>{points}</c:{tag}>"

    return (
        f'<c:chartSpace xmlns:c="{_C}" xmlns:a="{_A}"><c:chart>{text("Water use by year")}<c:plotArea><c:barChart><c:ser>'
        f"<c:tx><c:v>Water pumped</c:v></c:tx><c:cat>{cache('strLit', '2025', '2026')}</c:cat>"
        f"<c:val>{cache('numLit', '40', '55')}</c:val></c:ser></c:barChart>"
        f"<c:catAx>{text('Year')}</c:catAx><c:valAx>{text('Million gallons')}</c:valAx></c:plotArea></c:chart></c:chartSpace>"
    )


def pptx_chart_bytes() -> bytes:
    """A slide with a chart, whose numbers are shown as a table."""
    slide = (
        f'<p:sld xmlns:p="{_P}" xmlns:a="{_A}" xmlns:r="{_R}"><p:cSld><p:spTree>'
        f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>Water use</a:t></a:r></a:p></p:txBody></p:sp>'
        f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="Chart 3" descr="{CHART_DESCRIPTION}"/></p:nvGraphicFramePr>'
        f'<a:graphic><a:graphicData uri="{_C}"><c:chart xmlns:c="{_C}" r:id="rId1"/></a:graphicData></a:graphic></p:graphicFrame>'
        "</p:spTree></p:cSld></p:sld>"
    )
    return _zip({
        "ppt/slides/slide1.xml": slide,
        "ppt/slides/_rels/slide1.xml.rels": _rels(("rId1", "../charts/chart1.xml")),
        "ppt/charts/chart1.xml": _chart_xml(),
    })


def docx_chart_bytes() -> bytes:
    """A Word file with a chart, which is not shown, and a picture that cannot be drawn."""
    def drawing(description: str, inside: str) -> str:
        return (
            f'<w:p><w:r><w:drawing><wp:inline><wp:docPr id="1" name="Object 1" descr="{description}"/>'
            f"<a:graphic><a:graphicData>{inside}</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
        )

    body = (
        "<w:p><w:r><w:t>Water use is below.</w:t></w:r></w:p>"
        + drawing(CHART_DESCRIPTION, f'<c:chart xmlns:c="{_C}" r:id="rId1"/>')
        + drawing("Drawing of the new pump house", '<a:blip r:embed="rId2"/>')
    )
    document = f'<w:document xmlns:w="{_W}" xmlns:r="{_R}" xmlns:a="{_A}" xmlns:wp="{_WP}"><w:body>{body}</w:body></w:document>'
    return _zip({
        "word/document.xml": document,
        "word/_rels/document.xml.rels": _rels(("rId1", "charts/chart1.xml"), ("rId2", "media/image1.emf")),
        "word/charts/chart1.xml": _chart_xml(),
        "word/media/image1.emf": b"not a picture that can be drawn",
    })


def docx_notes_bytes() -> bytes:
    """A Word file with a footnote and an endnote."""
    def note(kind: str, text: str) -> str:
        return f'<w:{kind}s xmlns:w="{_W}"><w:{kind} w:id="2"><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:{kind}></w:{kind}s>'

    def para(text: str, kind: str = "") -> str:
        mark = f'<w:r><w:{kind}Reference w:id="2"/></w:r>' if kind else ""
        return f"<w:p><w:r><w:t>{text}</w:t></w:r>{mark}</w:p>"

    body = para("The levy rises by two percent.", "footnote") + para("Streets cost the most.", "endnote") + para("The council votes in December.")
    return _zip({
        "word/document.xml": f'<w:document xmlns:w="{_W}"><w:body>{body}</w:body></w:document>',
        "word/footnotes.xml": note("footnote", "Before state aid."),
        "word/endnotes.xml": note("endnote", "From the 2026 audit."),
    })


def xlsx_bytes(columns: int = 14) -> bytes:
    """A report title above the real header row, and more columns than fit across one page."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Annual budget report"])
    ws.append([f"Column {i}" for i in range(1, columns + 1)])
    ws.append([f"value-{i}" for i in range(1, columns + 1)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def tagged_pdf_bytes() -> bytes:
    from weasyprint import HTML

    return HTML(string='<html lang="en"><head><title>Plan</title></head><body><h1>Plan</h1><p>Text</p></body></html>').write_pdf(
        pdf_variant="pdf/ua-1"
    )


def sample_agenda(finalized: bool = True) -> tuple[dict, dict[str, bytes]]:
    """An agenda with one attachment of every supported kind, and the bytes behind each object key."""
    kinds = [
        ("PDF", "plan.pdf", "Comprehensive plan", tagged_pdf_bytes()),
        ("DOCX", "report.docx", "Staff report", docx_bytes()),
        ("PPTX", "slides.pptx", "Drainage slides", pptx_bytes()),
        ("XLSX", "budget.xlsx", "Budget", xlsx_bytes()),
        ("CSV", "fees.csv", "Fees", b"Fee,Amount\nPermit,100\n"),
        ("TEXT", "note.txt", "Note", b"A short note."),
        ("PNG", "trail.png", "Trail map", png_bytes()),
    ]
    documents = [
        {
            "id": n, "position": n, "title": title, "filename": filename, "doc_type": dtype,
            "object_key": filename, "sha256": str(n), "alt_text": AGENDA_IMAGE_ALT if dtype == "PNG" else "",
        }
        for n, (dtype, filename, title, _) in enumerate(kinds, start=1)
    ]
    agenda = {
        "id": 7, "title": "City Council Regular Meeting", "body": "City Council", "meeting_date": "2027-03-01",
        "meeting_time": "18:30", "status": "Finalized Agendas" if finalized else "In-Progress Agendas",
        "finalized_at": "2027-02-20T12:00:00" if finalized else None,
        "minutes_status": "approved", "minutes_attendance": "All members present.", "minutes_notes": "",
        "items": [
            {
                "id": 1, "position": 1, "title": "Variance request", "section": "New Business",
                "description": "Lake Street variance.", "presenter": "Planner", "recommended_motion": "Approve.",
                "fiscal_impact": "None", "revision_status": "", "minutes_action": "Approved",
                "documents": documents,
            },
        ],
    }
    return agenda, {filename: data for _, filename, _, data in kinds}


def agenda_with_inline_documents() -> tuple[dict, dict[str, bytes]]:
    """An agenda whose PDFs the packet shows as text: two made from templates, and one with an approved web version.

    The packet reads a template's text from the `.source.json` file that is stored beside the PDF.
    """
    agenda, _ = sample_agenda()
    item = agenda["items"][0]
    sources = {
        "resolution.pdf": {
            "doc_kind": "resolution", "doc_number": "2027-01", "number_line": "RESOLUTION NO. 2027-01",
            "title": "Approving the Lake Street variance",
            "body": "[center]**RESOLUTION NO. 2027-01**[/center]\n\n[title]Approving the Lake Street variance[/title]\n\n"
                    "WHEREAS the owner asked for a smaller setback; and\n\nWHEREAS the neighbors were told by mail;\n\n"
                    "NOW, THEREFORE, BE IT RESOLVED that the variance is approved.",
        },
        "ordinance.pdf": {
            "doc_kind": "ordinance", "doc_number": "2027-02", "number_line": "ORDINANCE NO. 2027-02",
            "title": "Setbacks on Lake Street",
            "body": "The City Council ordains:\n\n**Section 1. Setback.**\n\nThe setback on Lake Street is 12 feet.\n\n"
                    "**Section 2. Effective date.**\n\nThis ordinance takes effect 30 days after it is published.",
        },
    }
    files = {"survey.pdf": tagged_pdf_bytes()}
    documents = []
    for filename, source in sources.items():
        files[filename] = tagged_pdf_bytes()
        files[f"{filename}.source.json"] = json.dumps(
            {**source, "signatory_primary": "Mayor", "signatory_secondary": "City Clerk", "attested": "Attested"}
        ).encode()
        documents.append({"title": source["title"], "filename": filename})
    documents.append({
        "title": "Neighbor survey", "filename": "survey.pdf",
        "accessible_html": "<h1>Neighbor survey</h1><p>Most neighbors agree.</p><h2>Answers</h2>"
                           "<table><thead><tr><th scope=\"col\">Answer</th><th scope=\"col\">Neighbors</th></tr></thead>"
                           "<tbody><tr><th scope=\"row\">For</th><td>9</td></tr><tr><th scope=\"row\">Against</th><td>2</td></tr></tbody></table>",
    })
    shared = {"doc_type": "PDF", "alt_text": ""}
    item["documents"] = [
        {**shared, "id": n, "position": n, "object_key": doc["filename"], "sha256": str(n), **doc}
        for n, doc in enumerate(documents, start=1)
    ]
    return agenda, files


def sample_code_chapters() -> tuple[list[dict], dict[int, str], dict[str, bytes]]:
    body = (
        "1. General rule.\na. First case.\nb. Second case.\n(1) Detail.\nContinuation of the detail.\n\n"
        "| Fee | Amount |\n|---|---|\n| Permit | $100 |"
    )

    def section(sec_id: int, number: str, title: str, text: str, children: list) -> dict:
        return {
            "id": sec_id, "node_type": "section", "section_number": number, "title": title,
            "article": "", "summary": "", "body": text, "ordinance_ref": "", "effective_date": "",
            "children": children,
        }

    chapters = [{
        "id": 1, "code_prefix": "Chapter 1", "title": "General Provisions", "description": "",
        "sections": [
            section(1, "101", "Title", body, [
                section(2, "101.1", "Scope", "Applies citywide.", [section(3, "101.1.1", "Limits", "None.", [])]),
            ]),
            section(4, "102", "Floodplain", "", []),
        ],
    }]
    return chapters, {4: "flood.pdf"}, {"flood.pdf": tagged_pdf_bytes()}


SAMPLE_COMPLIANCE_PROGRAM = {
    "id": 3, "program_type": "rental", "property_address": "100 Main St", "parcel_id": "P-1", "unit_count": 2,
    "owner_name": "Owner", "local_agent_name": "", "local_agent_phone": "", "last_inspected_date": "2027-01-05",
    "last_result": "passed", "inspector": "Inspector", "next_inspection_date": "2028-01-05", "status": "active",
    "certificate_number": "CMP-2027-0003",
}

SAMPLE_UTILITY_BILL = {
    "account_number": "UTIL-1001", "amount_due": "$84.50", "due_date": "2027-03-15", "bill_type": "utility",
    "statement_meta": {"utility_name": "City Utilities", "billing_phone": "555-0100"},
}
