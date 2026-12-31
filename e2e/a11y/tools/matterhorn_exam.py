"""PDFs with one fault each, and sound ones, mixed among the samples the AI judge reads for the Matterhorn Protocol.

The judge is not told which these are. If it passes a faulty file on that file's condition, its answers for that
condition do not count. Every word here is made up.
"""
from __future__ import annotations

import pathlib

from matterhorn_checks import drop, rename, retag
import pdf_judge_exam as wcag
from PIL import Image, ImageDraw
from pypdf.generic import ArrayObject, DictionaryObject, NameObject

_doc, _page = wcag._doc, wcag._page
FIELD = "<span data-tag='Form' title='{}' style='display:inline-block;width:{}em;border-bottom:0.75pt solid #000'>&#160;</span>"
LINE = "<span style='display:inline-block;width:{}em;border-bottom:0.75pt solid #000'>&#160;</span>"
BOX = "<span style='display:inline-block;width:9pt;height:9pt;border:1pt solid #000'>&#160;</span>"
PICTURE = "<img style='width:300pt' src='{}' alt='{}'>"
SPENDING = "Bar chart of spending: Water the most, then Roads, then Parks"


def _table_picture() -> str:
    picture = Image.new("RGB", (420, 150), "white")
    pen = ImageDraw.Draw(picture)
    for row, cells in enumerate((("License", "Fee", "Good for"), ("Dog", "$12", "1 year"), ("Cat", "$8", "1 year"), ("Kennel", "$90", "2 years"))):
        for column, words in enumerate(cells):
            box = (column * 140, row * 37, column * 140 + 139, row * 37 + 36)
            pen.rectangle(box, outline="black", fill="#dbe4f5" if row == 0 else "white")
            pen.text((box[0] + 8, box[1] + 8), words, fill="black", font_size=16)
    return wcag._png(picture)


def _map_piece(number: int) -> str:
    """A quarter of one simple map: a road and a lake that run over the edges."""
    whole = Image.new("RGB", (400, 240), "#e7efe0")
    pen = ImageDraw.Draw(whole)
    pen.line((0, 40, 400, 200), fill="#444444", width=14)
    pen.ellipse((130, 70, 290, 190), fill="#3b82f6")
    left, top = (number % 2) * 200, (number // 2) * 120
    return wcag._png(whole.crop((left, top, left + 200, top + 120)))


def _as_text(tag: DictionaryObject) -> None:
    rename("P")(tag)
    drop("/Alt")(tag)


def _swap_headers(data: bytes) -> bytes:
    """Give the cells of each row the header cells of the other row."""
    order: list[list] = []
    retag(data, "TD", lambda cell: order.append(list(cell["/A"]["/Headers"])))
    turn = iter([*order[len(order) // 2:], *order[:len(order) // 2]])
    return retag(data, "TD", lambda cell: cell["/A"].__setitem__(NameObject("/Headers"), ArrayObject(next(turn))))


def _table(rows: list[tuple[str, ...]], caption: str, first: str = "th scope='row'", head: str = "th scope='col'") -> str:
    def cell(kind: str, words: str) -> str:
        return f"<{kind}>{words}</{kind.split()[0]}>"
    top = "".join(cell(head, words) for words in rows[0])
    body = "".join("<tr>" + cell(first, row[0]) + "".join(cell("td", words) for words in row[1:]) + "</tr>" for row in rows[1:])
    return f"<table><caption>{caption}</caption><tr>{top}</tr>{body}</table>"


def files() -> list[tuple[str, str, bool, bytes]]:
    """(name, condition, is it good, the PDF)."""
    pets = [("", "New", "Renewal"), ("Dog", "$12.00", "$10.00"), ("Cat", "$8.00", "$6.00")]
    bold = "<style>.k td:first-child, .t tr:first-child td { font-weight:bold; background:#1e3a8a; color:#fff }</style>"
    run = "<p style='font-size:8pt;margin-bottom:14pt'>Oakridge fee schedule, adopted 2027 · Sheet {} of 2</p>"
    two_sheets = run.format(1) + "<h1>Fee schedule</h1><p>A dog license costs twelve dollars.</p><div class='page-break'></div>" + run.format(2) + "<p>A cat license costs eight dollars.</p>"
    letter = "<p>Dear neighbor,</p><p>The city will repair your street in May. Please move your car by 7:00.</p>"
    steps = (
        "<p style='position:relative;top:44pt'>3. Mail the form to City Hall.</p><p>2. Sign the form.</p>"
        "<p style='position:relative;top:-44pt'>1. Fill in every line of the form.</p>"
    )
    signs = "<p>Adopted.</p><p style='position:relative;top:22pt'>Signature of the Clerk</p><p style='position:relative;top:-22pt'>Attested by the Clerk</p>"
    chart = PICTURE.format(wcag._chart(), SPENDING)
    pieces = "".join(f"<img style='width:150pt;height:90pt;display:inline-block' src='{_map_piece(n)}' alt='Part {n + 1} of the lake map'>" for n in range(4))
    note = "<p>The levy rises by two percent.<sup{}>1</sup></p><p>Streets cost the most.</p><p style='font-size:7.5pt;margin-top:60pt'{}><sup>1</sup> Before state aid.</p>"
    struck = "<p>Words with a line through them are taken out of the code.</p><p>Dogs may run <span style='text-decoration:line-through'>at large</span> on a leash in parks.</p>"
    pets_table = _doc("Pet licenses", _page("Pet licenses", _table(pets, "Yearly fees")))

    def spoilt(title: str, body: str, role: str, to: str) -> bytes:
        return retag(_doc(title, _page(title, body)), role, rename(to))

    return [
        ("ornament", "01-001", False, _doc("Street repair", _page("Street repair", "<p>Work starts in May.</p><p style='text-align:center'>~ ~ * ~ ~ * ~ ~</p><p>It ends in June.</p>"))),
        ("sheet-number", "01-001", False, _doc("Fee schedule", two_sheets, "@page { @bottom-right { content: none } }")),
        ("deadline-outside", "01-002", False, _doc("Your right to appeal", _page("Your right to appeal", "<p>You may appeal this decision.</p>"), "@page { @top-center { content: 'Appeal by January 4, 2027' } }")),
        ("sentence-outside", "01-002", False, _doc("Dog license", _page("Dog license", "<p>Bring a proof of the rabies shot.</p><p data-tag='Watermark'>The fee is not paid back.</p><p>Pay at City Hall.</p>"))),
        ("letter-quoted", "01-006", False, spoilt("Street repair", "<p>The city will repair your street in May. Please move your car by 7:00.</p>", "P", "BlockQuote")),
        ("sentence-note", "01-006", False, _doc("Council meeting", _page("Council meeting", "<p data-tag='Note'>The council meets on the first Monday of each month at 6:30 PM.</p><p>Everybody may speak.</p>"))),
        ("struck", "04-001", False, _doc("Amendment", _page("Amendment", struck))),
        ("red", "04-001", False, _doc("Your bills", _page("Your bills", wcag._overdue("")))),
        ("title-number", "06-004", False, _doc("Document 2", _page("Dog license application", "<p>Fill in one for each dog.</p>"))),
        ("title-other", "06-004", False, _doc("Snow removal contract", _page("Dog license application", "<p>Fill in one for each dog.</p>"))),
        ("steps", "09-001", False, _doc("How to apply", _page("How to apply", steps))),
        ("signs", "09-001", False, _doc("Resolution of thanks", _page("Resolution of thanks", signs))),
        ("table-in-heading", "09-002", False, _doc("Pet licenses", _page("Pet licenses", f"<h2>What a license costs {_table(pets, 'Yearly fees')}</h2>"))),
        ("letter-in-heading", "09-002", False, _doc("Street repair", f"{wcag.HEAD}<h1>Street repair<div style='font-size:9.5pt;font-weight:normal'>{letter}</div></h1>")),
        ("spanish", "11-007", False, wcag._foreign("Recogida de basura", "<h1>Recogida de basura</h1><p>Deje los contenedores en la acera antes de las siete de la mañana.</p>")),
        ("chart-as-text", "13-001", False, retag(_doc("Spending", _page("Spending", f"<p>Where the money goes.</p>{chart}")), "Figure", _as_text)),
        ("loose-caption", "13-003", False, _doc("Spending", _page("Spending", f"{chart}<p style='font-size:8pt'><em>Figure 1. Spending by department in 2026</em></p>"))),
        ("map-in-pieces", "13-006", False, _doc("Lake Road", _page("Lake Road", f"<div style='width:310pt;font-size:0;line-height:0'>{pieces}</div>"))),
        ("table-as-picture", "13-007", False, _doc("License fees", _page("License fees", PICTURE.format(_table_picture(), "Table of license fees: dog $12, cat $8, kennel $90")))),
        ("words-as-picture", "13-008", False, _doc("Visiting City Hall", _page("Visiting City Hall", PICTURE.format(wcag._words_picture(), "Picture of a notice about City Hall")))),
        ("plain-heading", "14-001", False, _doc("Trash and recycling", _page("Trash and recycling", "<p style='font-size:16pt;font-weight:bold'>Holiday schedule</p><p>Pickup is one day later.</p>"))),
        ("rows-unmarked", "15-001", False, _doc("Pet licenses", bold + _page("Pet licenses", f"<div class='k'>{_table(pets, 'Yearly fees', first='td')}</div>"))),
        ("columns-unmarked", "15-002", False, _doc("Pet licenses", bold + _page("Pet licenses", f"<div class='t'>{_table(pets, 'Yearly fees', head='td')}</div>"))),
        ("layout-table", "15-004", False, _doc("Street repair", _page("Street repair", f"<table><tr><td>Public Works<br>1 Town Sq<br>651-555-0100</td><td>{letter}</td></tr></table>"))),
        ("headers-swapped", "15-005", False, _swap_headers(pets_table)),
        ("typed-steps", "16-003", False, _doc("How to apply", _page("How to apply", "<p>1. Fill in the form.<br>2. Sign it.<br>3. Mail it to City Hall.</p>"))),
        ("dashes", "16-003", False, _doc("What to bring", _page("What to bring", "<p>• Proof of a rabies shot</p><p>• Twelve dollars</p><p>• A photo of the dog</p>"))),
        ("formula", "17-001", False, _doc("Your water bill", _page("Your water bill", "<p>This is how a bill is worked out:</p><p style='text-align:center'>B = 12.00 + 4.10 × (g − 2,000) ÷ 1,000</p><p>Here g is the gallons used.</p>"))),
        ("running-head", "18-001", False, _doc("Fee schedule", two_sheets, "@page { @bottom-right { content: none } }")),
        ("footnote-paragraph", "19-001", False, _doc("Budget", _page("Budget", note.format(" data-tag='Reference'", "")))),
        ("reference-unmarked", "19-002", False, _doc("Budget", _page("Budget", note.format("", " data-tag='Note'")))),
        ("blanks", "24-001", False, _doc("Dog license", _page("Dog license", f"<p>Name of the owner: {LINE.format(16)}</p><p>Signed: {LINE.format(12)} Date: {LINE.format(6)}</p>"))),
        ("boxes", "24-001", False, _doc("Your choice", _page("Your choice", f"<p>Mark one and hand this in.</p><p>{BOX} Weekly pickup</p><p>{BOX} Monthly pickup</p>"))),
        # Sound files. Each is near a fault above.
        ("good-letter", "01-006", True, _doc("Street repair", _page("Street repair", letter))),
        ("good-sheets", "18-001", True, _doc("Fee schedule", "<h1>Fee schedule</h1><p>A dog license costs twelve dollars.</p><p class='page-break'>A cat license costs eight dollars.</p>")),
        ("good-chart", "13-001", True, _doc("Spending", _page("Spending", f"<p>Where the money goes.</p>{chart}"))),
        ("good-heading", "14-001", True, _doc("Trash and recycling", _page("Trash and recycling", "<h2>Holiday schedule</h2><p>Pickup is one day later.</p>"))),
        ("good-table", "15-001", True, pets_table),
        ("good-steps", "16-003", True, _doc("How to apply", _page("How to apply", "<ol><li>Fill in the form.</li><li>Sign it.</li><li>Mail it to City Hall.</li></ol>"))),
        ("good-notes", "19-001", True, _doc("Budget", _page("Budget", note.format(" data-tag='Reference'", " data-tag='Note'")))),
        ("good-blanks", "24-001", True, _doc("Dog license", _page("Dog license", f"<p>Name of the owner: {FIELD.format('Name of the owner', 16)}</p><p>Signed: {FIELD.format('Signature', 12)} Date: {FIELD.format('Date', 6)}</p>"))),
    ]


def write(folder: pathlib.Path) -> None:
    for name, _, _, data in files():
        (folder / f"{name}.pdf").write_bytes(data)
