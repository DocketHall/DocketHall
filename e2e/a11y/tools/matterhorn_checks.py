"""The script checks of the Matterhorn run, each with small PDFs that hold the fault it must find.

Three kinds, by the names e2e/a11y/matterhorn/conditions.json uses:
- ABSENT: what a file must not hold for a condition to be beside the point, such as sound. Each returns what it found.
- CHECKS: faults. Each returns None when the file has nothing of that kind, or a list of the faults.
- ONLY_WITH: whether a file has what a condition is about, such as a table.

Run it in the API's test image: e2e/a11y/tools/matterhorn.py does.
"""
from __future__ import annotations

from collections.abc import Callable
import io
import pathlib
import re
from typing import Any

import pdf_a11y_results as wcag
import pdf_judge_exam as exam
from matterhorn_file import File, Tag, is_picture
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    StreamObject,
    TextStringObject,
)

_wcag = wcag.script_checks()
PAGE_NUMBER = re.compile(r"Page \d+( of \d+)?")
MARGIN = 44  # points. Every page's own text starts further in than this
MEDIA = {"/Sound", "/Movie", "/Screen", "/3D", "/RichMedia"}
NUMBERING = {"Decimal": r"\d+", "UpperRoman": r"[IVXLC]+", "LowerRoman": r"[ivxlc]+", "UpperAlpha": r"[A-Z]+", "LowerAlpha": r"[a-z]+"}
LABEL = re.compile(r"\(?(?:\w+\.)*(\d+|[A-Za-z]|[ivxlcIVXLC]+)[.)](?:\s|$)")
# Pieces that a tall bracket or brace is built from, and lines that a radical or arrow is stretched with
PIECES = re.compile(r"[\u239b-\u23b3\u23b7\u23d0\u23af\u2502\u2500]")
FONTS = pathlib.Path("/usr/share/fonts/truetype/liberation")
FONT_LICENSE = pathlib.Path("/usr/share/doc/fonts-liberation/copyright")


# ----- what must be absent -----


def _notes(file: File, wanted: Callable[[str], bool]) -> list[str]:
    return [f"page {page + 1}: a {str(note.get('/Subtype'))[1:]} annotation" for page, note in file.annotations if wanted(str(note.get("/Subtype")))]


def _actions(file: File) -> list[str]:
    found = ["an action of its own (AA)" for _ in file.with_key("/AA")]
    opened = file.root.get("/OpenAction")
    if isinstance(opened, DictionaryObject):
        found.append("an action when the file is opened")
    links = [note["/A"].get("/S") for _, note in file.annotations if "/A" in note]
    return found + [f"an action of type {kind}" for kind in links if kind not in ("/URI", "/GoTo")]


def _rect(note: DictionaryObject) -> tuple[float, float, float, float]:
    ax, ay, bx, by = (float(v) for v in note["/Rect"])
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


def _picture_links(file: File) -> list[str]:
    found = ["a picture inside a link" for tag in file.role("Link") if any(one.role == "Figure" for one in tag.under())]
    for page, note in file.annotations:
        if note.get("/Subtype") != "/Link":
            continue
        x0, y0, x1, y1 = _rect(note)
        for one in file.drawn:
            if one.kind == "image" and one.page == page and one.box[0] < x1 and one.box[2] > x0 and one.box[1] < y1 and one.box[3] > y0:
                found.append(f"page {page + 1}: a picture under a link")
    return found


ABSENT: dict[str, Callable[[File], list[str]]] = {
    "role_map": lambda f: ["tags of its own, with a role map"] if f.with_key("/RoleMap") else [],
    "actions": _actions,
    "scripts": lambda f: ["a script" for one in f.objects if "/JS" in one or "/JavaScript" in one or one.get("/S") == "/JavaScript"],
    "media": lambda f: _notes(f, MEDIA.__contains__) + ["a media clip" for one in f.objects if one.get("/S") in ("/Rendition", "/MR", "/MCD", "/MCS")],
    "hidden_text": lambda f: ["invisible text, as text recognition writes it" for one in f.drawn if one.kind == "text" and one.hidden],
    "east_asian_tags": lambda f: [f"a {tag.role} tag" for tag in f.role("Ruby", "RB", "RT", "RP", "Warichu", "WT", "WP")],
    "stretched": lambda f: ["stretched characters" for one in f.drawn if one.kind == "text" and (one.stretch != 100 or PIECES.search(one.words))],
    "picture_links": _picture_links,
    "replacement_text": lambda f: ["ActualText" for _ in f.with_key("/ActualText")],
    "deep_headings": lambda f: ["a heading at level 6, which may stand for a deeper one" for _ in f.role("H6")],
    "threads": lambda f: ["article threads" for _ in f.with_key("/Threads", "/B")] if "/Threads" in f.root else [],
    "form_fields": lambda f: _notes(f, "/Widget".__eq__) + (["a form"] if "/AcroForm" in f.root else []),
    "other_annotations": lambda f: _notes(f, lambda kind: kind != "/Link"),
    "image_maps": lambda f: ["IsMap" for _ in f.with_key("/IsMap")],
    "other_encodings": lambda f: [
        f"a font with the encoding {font.get('/Encoding')}" for font in f.fonts
        if font.get("/Subtype") == "/Type0" and font.get("/Encoding") not in ("/Identity-H", "/Identity-V")
    ],
    "simple_fonts": lambda f: [
        f"a font of type {font.get('/Subtype')}" for font in f.fonts if font.get("/Subtype") not in ("/Type0", "/CIDFontType2")
    ],
    "cid_sets": lambda f: ["a CIDSet" for _ in f.with_key("/CIDSet")],
}


# ----- faults -----


def _flat(words: str) -> str:
    return re.sub(r"\s", "", words).lower()


def untagged_words(file: File) -> list[str] | None:
    """Words outside the tags must be a page number, or be said in the tags too."""
    tagged = _flat("".join(file.words.values()))
    loose = [one for one in file.artifacts() if one.kind == "text" and one.words.strip()]
    return [
        f"page {one.page + 1}: {one.words.strip()[:60]!r} is not in the tags" for one in loose
        if not PAGE_NUMBER.fullmatch(one.words.strip()) and _flat(one.words) not in tagged
    ]


def pictures(file: File) -> list[str]:
    """An image is in a Figure or is decoration. So is a shape, but for thin lines such as the one under a link."""
    wrong = []
    for one in file.drawn:
        thin = min(one.box[2] - one.box[0], one.box[3] - one.box[1]) <= 2
        if one.kind == "text" or one.artifact is not None or (one.kind == "path" and thin):
            continue
        tag = file.owner.get((one.page, one.mcid)) if one.mcid is not None else None
        if tag is None or "Figure" not in (tag.role, *tag.above):
            wrong.append(f"page {one.page + 1}: {'an image' if one.kind == 'image' else 'a shape'} is tagged {tag.role if tag else 'nowhere'}")
    return wrong


def bare_words(file: File) -> list[str]:
    """Words sit in an element that says what they are, not straight in one that only groups others."""
    wrong = []
    for tag in file.tags:
        words = "".join(file.words.get(mark, "") for mark in tag.marks).strip()
        kind = next((role for role in (tag.role, *reversed(tag.above)) if role not in ("Span", "NonStruct")), "Root")
        if words and kind in ("Root", "Document", "Part", "Art", "Sect", "Div", "L", "LI", "Table", "THead", "TBody", "TR"):
            wrong.append(f"{words[:40]!r} is straight in {kind}")
    return wrong


def empty_elements(file: File) -> list[str]:
    return [
        f"an empty {tag.role}" for tag in file.role("P", "Caption", "Note", "H1", "H2", "H3", "H4", "H5", "H6", "LI", "L", "Table")
        if not file.said(tag) and not any(one.role in ("Figure", "Form") for one in tag.under())
    ]


def heading_tags(file: File) -> list[str] | None:
    found = [tag.role for tag in file.tags if re.match(r"H(?!$)|h\d|Head", tag.role)]
    return [f"a heading is tagged {role}" for role in found if not re.fullmatch(r"H[1-6]", role)] if found else None


def cell_headers(file: File) -> list[str] | None:
    """Each data cell names its header cells, and they are header cells of its own table, in its row or column."""
    cells = file.role("TD")
    wrong = []
    for table in file.role("Table"):
        names = {str(tag.element.get("/ID")) for tag in table.under() if tag.role == "TH"}
        for cell in (tag for tag in table.under() if tag.role == "TD"):
            named = [str(one) for one in cell.attributes().get("/Headers", [])]
            if not named or not set(named) <= names:
                wrong.append(f"the cell {file.said(cell)[:40]!r} names no header cell of its table")
    return wrong if cells else None


def _ordered(file: File, one: Tag) -> list[str]:
    """The numbers or letters that a list's items begin with, or nothing for a list of bullets."""
    labels = [LABEL.match(file.said(item)) for item in one.kids if item.role == "LI"]
    return [label[1] for label in labels if label] if labels and all(labels) else []


def list_numbering(file: File) -> list[str] | None:
    lists = [(one, labels) for one in file.role("L") if (labels := _ordered(file, one))]
    wrong = []
    for one, labels in lists:
        said = str(one.attributes().get("/ListNumbering", ""))[1:]
        if said not in NUMBERING:
            wrong.append(f"the list that begins {file.said(one)[:40]!r} says {said or 'nothing'} about its numbers")
        elif not all(re.fullmatch(NUMBERING[said], label) for label in labels):
            wrong.append(f"the list that begins {file.said(one)[:40]!r} says {said}")
    return wrong if lists else None


def page_furniture(file: File) -> list[str] | None:
    """Text in a page's margin, and every page number, is a Header or Footer artifact. Text in any artifact says its kind."""
    wrong, any_found = [], False
    for one in (one for one in file.drawn if one.kind == "text" and one.words.strip()):
        height = float(file.reader.pages[one.page].mediabox.height)
        above, below = one.box[1] > height - MARGIN, one.box[1] < MARGIN
        if not (above or below or one.artifact is not None or PAGE_NUMBER.fullmatch(one.words.strip())):
            continue
        any_found = True
        said = one.artifact or {}
        right = ("/Header",) if above else ("/Footer",) if below else ("/Header", "/Footer", "/Watermark")
        if said.get("/Type") != "/Pagination" or said.get("/Subtype") not in right:
            wrong.append(f"page {one.page + 1}: {one.words.strip()[:40]!r} is not marked as a {' or '.join(kind[1:].lower() for kind in right)}")
    return wrong if any_found else None


def printed_fields(file: File) -> list[str] | None:
    fields = file.role("Form")
    return [
        "a blank to fill in has no PrintField attributes" for tag in fields
        if tag.element.get("/A", {}).get("/O") != "/PrintField" or tag.attributes().get("/Role") not in ("/tv", "/cb", "/rb", "/pb")
    ] if fields else None


def link_places(file: File) -> list[str] | None:
    """Each link's box is over the words of the tag that holds it, so its place in the tags is its place in the text."""
    if not file.annotations:
        return None
    owners: dict[int, Tag] = {}
    for tag in file.tags:
        kids = tag.element.get("/K")
        kids = [] if kids is None else kids.get_object()
        for kid in (one.get_object() for one in (kids if isinstance(kids, list) else [kids])):
            if isinstance(kid, dict) and kid.get("/Type") == "/OBJR":
                owners[id(kid["/Obj"].get_object())] = tag
    wrong = []
    for page, note in file.annotations:
        tag = owners.get(id(note))
        x0, y0, x1, y1 = _rect(note)
        starts = [one.box for one in file.drawn if one.kind == "text" and tag and (one.page, one.mcid) in tag.marks and one.words.strip()]
        if tag is None or not any(x0 - 1 <= left <= x1 and y0 - 1 <= base <= y1 for left, base, _, _ in starts):
            wrong.append(f"page {page + 1}: a link is not over the words of its tag")
    return wrong


def font_licenses(file: File) -> list[str]:
    """Every font is one of the Liberation fonts, whose license lets any document embed them, and allows it in its own flags."""
    from fontTools.ttLib import TTFont

    license_text = " ".join(FONT_LICENSE.read_text(encoding="utf-8").split()) if FONT_LICENSE.exists() else ""
    if "SIL OPEN FONT LICENSE Version 1.1" not in license_text or "can be bundled, embedded, redistributed" not in license_text.replace(" . ", " "):
        return ["the license of the Liberation fonts was not found"]
    allowed = {path.stem.lower().replace("-regular", "").replace("-", ""): path for path in FONTS.glob("*.ttf")}
    wrong = []
    for name in sorted({str(font["/BaseFont"]).lstrip("/").split("+")[-1] for font in file.fonts}):
        path = allowed.get(name.lower().replace("-", ""))
        if path is None:
            wrong.append(f"the font {name} has no license here")
        elif TTFont(path)["OS/2"].fsType != 0:
            wrong.append(f"the font {name} limits embedding")
    return wrong


CHECKS: dict[str, Callable[[File], list[str] | None]] = {
    "untagged_words": untagged_words, "pictures": pictures, "bare_words": bare_words, "empty_elements": empty_elements, "heading_tags": heading_tags, "cell_headers": cell_headers,
    "list_numbering": list_numbering, "page_furniture": page_furniture, "printed_fields": printed_fields, "link_places": link_places,
    "cid_maps": lambda f: [
        "a font does not say which glyph each character is" for font in f.fonts if font.get("/Subtype") == "/CIDFontType2"
        and font.get("/CIDToGIDMap") != "/Identity" and not isinstance(font.get("/CIDToGIDMap"), StreamObject)
    ],
    "font_licenses": font_licenses,
    "title": lambda f: _wcag["title"](f.data), "language": lambda f: _wcag["language"](f.data), "order": lambda f: _wcag["order"](f.data),
}
ONLY_WITH: dict[str, Callable[[File], bool]] = {
    "has_tables": lambda f: bool(f.role("Table")),
    "has_pictures": lambda f: bool(f.role("Figure")) or any(is_picture(one) for one in f.objects),
}


# ----- planted faults -----


def change(data: bytes, edit: Callable[[PdfWriter], None]) -> bytes:
    writer = PdfWriter(clone_from=io.BytesIO(data))
    edit(writer)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def retag(data: bytes, role: str, edit: Callable[[DictionaryObject], None]) -> bytes:
    """Change every tag with this role."""
    def on(writer: PdfWriter) -> None:
        for one in list(writer._objects):
            if isinstance(one, DictionaryObject) and one.get("/S") == f"/{role}" and "/P" in one:
                edit(one)
    return change(data, on)


def rename(role: str) -> Callable[[DictionaryObject], None]:
    return lambda tag: tag.__setitem__(NameObject("/S"), NameObject(f"/{role}"))


def drop(*names: str) -> Callable[[DictionaryObject], None]:
    return lambda tag: [tag.pop(name, None) for name in names] and None


def redraw(data: bytes, old: bytes, new: bytes) -> bytes:
    def on(writer: PdfWriter) -> None:
        for page in writer.pages:
            stream = DecodedStreamObject()
            drawing = page.get_contents().get_data()
            if old not in drawing:
                raise ValueError(f"Nothing to change: the page has no {old!r}")
            stream.set_data(drawing.replace(old, new))
            page[NameObject("/Contents")] = writer._add_object(stream)
    return change(data, on)


def _named(values: dict[str, Any]) -> DictionaryObject:
    return DictionaryObject({NameObject(name): value for name, value in values.items()})


def _note(kind: str) -> Callable[[PdfWriter], None]:
    def on(writer: PdfWriter) -> None:
        note = _named({"/Type": NameObject("/Annot"), "/Subtype": NameObject(kind), "/Rect": ArrayObject([NumberObject(n) for n in (10, 10, 40, 40)])})
        writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(note)])
    return on


def _each_font(subtype: str, edit: Callable[[DictionaryObject], None]) -> Callable[[PdfWriter], None]:
    def on(writer: PdfWriter) -> None:
        for one in list(writer._objects):
            if isinstance(one, DictionaryObject) and one.get("/Type") == "/Font" and one.get("/Subtype") == subtype:
                edit(one)
    return on


def planted() -> dict[str, list[bytes]]:
    """For each check, small PDFs that each hold its fault."""
    def doc(body: str, css: str = "") -> bytes:
        return exam._doc("Fees", f"<h1>Fees</h1>{body}", css)

    script = _named({"/S": NameObject("/JavaScript"), "/JS": TextStringObject("app.beep();")})
    plain, link = doc("<p>Words</p>"), doc("<p>See the <a href='https://example.gov/f'>fee list</a>.</p>")
    picture = f"<img style='width:200pt' src='{exam._chart()}' alt='Bar chart'>"
    table = doc("<table><tr><th scope='col'>Animal</th><th scope='col'>Fee</th></tr><tr><th scope='row'>Dog</th><td>$12</td></tr></table>")
    steps = doc("<ol><li>Sign</li><li>Mail</li></ol>")
    blank = doc("<p>Clerk: <span data-tag='Form' title='Signature'>&#160;</span></p>")

    def at_root(name: str, value: Any) -> Callable[[PdfWriter], None]:
        return lambda writer: writer.root_object.__setitem__(NameObject(name), value)

    def set_font(name: str, value: Any) -> Callable[[DictionaryObject], None]:
        return lambda font: font.__setitem__(NameObject(name), value)

    old = wcag.planted_faults()
    return {
        "role_map": [change(plain, lambda w: w.root_object["/StructTreeRoot"].__setitem__(NameObject("/RoleMap"), _named({"/Chapter": NameObject("/Sect")})))],
        "actions": [
            change(plain, lambda w: w.pages[0].__setitem__(NameObject("/AA"), _named({"/O": script}))), change(plain, at_root("/OpenAction", script)),
            change(link, lambda w: w.pages[0]["/Annots"][0].get_object().__setitem__(NameObject("/A"), _named({"/S": NameObject("/Launch")}))),
        ],
        "scripts": [change(plain, at_root("/OpenAction", script))],
        "media": [change(plain, _note(kind)) for kind in sorted(MEDIA)],
        "hidden_text": [redraw(plain, b"BT\n", b"BT\n3 Tr\n")],
        "east_asian_tags": [retag(plain, "P", rename("Ruby")), retag(plain, "P", rename("Warichu"))],
        "stretched": [redraw(plain, b"BT\n", b"BT\n150 Tz\n")],
        "picture_links": [doc(f"<p><a href='https://example.gov/f'>{picture}</a></p>")],
        "replacement_text": [retag(plain, "P", lambda tag: tag.__setitem__(NameObject("/ActualText"), TextStringObject("Words")))],
        "deep_headings": [doc("<h2>A</h2><h3>B</h3><h4>C</h4><h5>D</h5><h6>E</h6>")],
        "threads": [change(plain, at_root("/Threads", ArrayObject([_named({"/F": _named({})})])))],
        "form_fields": [old["fields"]],
        "other_annotations": [change(plain, _note(kind)) for kind in ("/Text", "/FileAttachment", "/PrinterMark", "/Oddity")],
        "image_maps": [change(link, lambda w: w.pages[0]["/Annots"][0].get_object()["/A"].__setitem__(NameObject("/IsMap"), BooleanObject(True)))],
        "other_encodings": [change(plain, _each_font("/Type0", set_font("/Encoding", NameObject("/UniJIS-UTF16-H"))))],
        "simple_fonts": [change(plain, _each_font("/Type0", set_font("/Subtype", NameObject(kind)))) for kind in ("/Type1", "/TrueType", "/Type3")],
        "cid_sets": [change(plain, _each_font("/CIDFontType2", lambda font: font["/FontDescriptor"].get_object().__setitem__(NameObject("/CIDSet"), NumberObject(0))))],
        "untagged_words": [doc("<p>You may appeal.</p>", "@page { @top-center { content: 'Appeal by January 4' } }")],
        "pictures": [retag(doc(picture), "Figure", rename("P")), retag(doc(picture), "Figure", rename("Div"))],
        "bare_words": [doc("<div>Loose words</div>"), doc("<div><h2>Fees</h2>Loose words</div>")],
        "empty_elements": [doc("<p>Words</p><p></p>")],
        "heading_tags": [retag(plain, "H1", rename("HI")), retag(plain, "H1", rename("Heading1"))],
        "cell_headers": [retag(table, "TD", lambda tag: tag["/A"].pop("/Headers")), retag(table, "TH", drop("/ID"))],
        "list_numbering": [
            retag(steps, "L", drop("/A")), retag(steps, "L", lambda tag: tag["/A"].__setitem__(NameObject("/ListNumbering"), NameObject("/Disc"))),
            retag(steps, "L", lambda tag: tag["/A"].__setitem__(NameObject("/ListNumbering"), NameObject("/LowerAlpha"))),
        ],
        "page_furniture": [
            redraw(plain, b"/Subtype /Footer", b""), redraw(plain, b"/Subtype /Footer", b"/Subtype /Header"),
            doc("<p style='position:fixed;bottom:-0.45in'>City of Oakridge</p>"), doc("<p>Page 1 of 1</p>"),
        ],
        "printed_fields": [retag(blank, "Form", drop("/A")), retag(blank, "Form", lambda tag: tag["/A"].pop("/Role"))],
        "link_places": [
            change(link, lambda w: w.pages[0]["/Annots"][0].get_object().__setitem__(NameObject("/Rect"), ArrayObject([NumberObject(n) for n in (300, 100, 380, 120)]))),
            retag(link, "Link", drop("/K")),
        ],
        "cid_maps": [change(plain, _each_font("/CIDFontType2", drop("/CIDToGIDMap"))), change(plain, _each_font("/CIDFontType2", set_font("/CIDToGIDMap", NameObject("/Other"))))],
        "font_licenses": [change(plain, _each_font("/Type0", set_font("/BaseFont", NameObject("/ABCDEF+Arial"))))],
        "title": [old["title"]], "language": [old["language"]], "order": [old["order"]],
        "has_tables": [table], "has_pictures": [doc(picture)],
    }


def prove(other_fonts: bool = False) -> dict[str, int]:
    """How many planted faults each check was given. Raises when one was missed, or when a check objects to a sound file.

    With ``other_fonts``, for a computer without the app's own fonts, their licenses are not looked for in the sound file.
    """
    given = planted()
    every: dict[str, Callable[[File], Any]] = {**ABSENT, **CHECKS, **ONLY_WITH}
    if set(given) != set(every):
        raise ValueError(f"No fault is planted for: {', '.join(sorted(set(every) - set(given)))}")
    missed = [f"{name} ({number})" for name, files in given.items() for number, data in enumerate(files, 1) if not every[name](File(data))]
    if missed:
        raise ValueError(f"These checks did not find the fault planted for them: {', '.join(missed)}")
    sound = File(exam._doc("Fees", "<h1>Fees</h1><p>Words</p><ol><li>One</li></ol><p>Clerk: <span data-tag='Form' title='Date'>&#160;</span></p>"
                           "<p>See the <a href='https://example.gov/f'>fee list</a>.</p>"))
    wrong = [name for name, check in every.items() if check(sound) and not (other_fonts and name == "font_licenses")]
    if wrong:
        raise ValueError(f"These checks object to a file without a fault: {', '.join(wrong)}")
    return {name: len(files) for name, files in given.items()}
