"""What veraPDF cannot judge in a tagged PDF, as far as a program can: order, links, contrast, bookmarks and fields.

Each check returns sentences about what is wrong, so an empty list is a pass.
"""

import io
import re
from collections import Counter

import pymupdf
from pypdf import PdfReader
from pypdf.generic import ContentStream

_UNCLEAR_LINK = re.compile(r"^(\(page \d+\)|\d+|https?://\S+|/\S+|here|click here|link|more|read more|open)?$", re.IGNORECASE)
_HEADING = re.compile(r"^/H[1-6]$")


def elements(reader: PdfReader):
    """Every element of the tag tree in reading order, as (element, its parents' roles, its [(page, MCID)])."""
    pages = {page.indirect_reference.idnum: number for number, page in enumerate(reader.pages)}

    def walk(element, page, above):
        if "/Pg" in element:
            page = pages[element.raw_get("/Pg").idnum]
        kids = element.get("/K")
        kids = [] if kids is None else kids.get_object()
        kids = [kid.get_object() for kid in (kids if isinstance(kids, list) else [kids])]
        marks, below = [], []
        for kid in kids:
            if isinstance(kid, int):
                marks.append((page, int(kid)))
            elif kid.get("/Type") == "/MCR":
                marks.append((pages[kid.raw_get("/Pg").idnum] if "/Pg" in kid else page, int(kid["/MCID"])))
            elif kid.get("/Type") != "/OBJR":
                below.append(kid)
        yield element, above, marks
        for kid in below:
            yield from walk(kid, page, (*above, str(element.get("/S"))))

    yield from walk(reader.trailer["/Root"]["/StructTreeRoot"].get_object(), 0, ())


def _times(a, b):
    """The transformation ``a`` followed by ``b``."""
    return (
        a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5],
    )


def mark_positions(reader: PdfReader) -> dict[tuple[int, int], tuple[float, float]]:  # noqa: C901, PLR0912
    """Where each piece of marked content starts, as (from the left, from the bottom) of its page.

    Slanted text is left out. It is the draft watermark, which lies across the page and has no place in its order.
    """
    found: dict[tuple[int, int], tuple[float, float]] = {}
    identity = (1, 0, 0, 1, 0, 0)
    for number, page in enumerate(reader.pages):
        ctm, saved, text, line, leading, mcid = identity, [], identity, identity, 0.0, None
        for operands, operator in ContentStream(page.get_contents(), reader).operations:
            values = [float(v) for v in operands] if operator in (b"cm", b"Tm", b"Td", b"TD", b"TL") else []
            if operator == b"q":
                saved.append(ctm)
            elif operator == b"Q":
                ctm = saved.pop()
            elif operator == b"cm":
                ctm = _times(values, ctm)
            elif operator == b"BT":
                text = line = identity
            elif operator == b"Tm":
                text = line = tuple(values)
            elif operator == b"TL":
                leading = values[0]
            elif operator in (b"Td", b"TD", b"T*"):
                x, y = values or (0.0, -leading)
                leading = -y if operator == b"TD" else leading
                text = line = _times((1, 0, 0, 1, x, y), line)
            elif operator == b"BDC":
                properties = operands[1] if isinstance(operands[1], dict) else {}
                mcid = properties.get("/MCID")
            elif operator == b"EMC":
                mcid = None
            elif operator in (b"Tj", b"TJ", b"'", b'"', b"Do") and mcid is not None:
                at = _times(identity if operator == b"Do" else text, ctm)
                if operator == b"Do" or abs(at[1]) < 0.01:
                    found.setdefault((number, int(mcid)), (at[4], at[5]))
    return found


def order_problems(reader: PdfReader) -> list[str]:
    """Places where the tags go back up the page, or back along a line. A step into a column to the right may go up."""
    positions = mark_positions(reader)
    problems, last = [], {}
    for element, _, marks in elements(reader):
        for page, mcid in marks:
            if (page, mcid) not in positions:
                continue
            x, y = positions[(page, mcid)]
            if page in last:
                before_x, before_y = last[page]
                up, same_line = y - before_y > 3, abs(y - before_y) <= 3
                if (up and x <= before_x + 1) or (same_line and x < before_x - 1):
                    problems.append(f"page {page + 1}: {element.get('/S')} is read after text that is below it or beside it")
            last[page] = (x, y)
    return problems


def link_problems(data: bytes) -> list[str]:
    problems = [
        "a link is inside another link" for element, above, _ in elements(PdfReader(io.BytesIO(data)))
        if element.get("/S") == "/Link" and "/Link" in above
    ]
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for page in pdf:
            said: dict[object, list[str]] = {}
            for link in page.get_links():
                box = link["from"] + (1, 1, -1, -1)
                # A link broken over two lines is two boxes with one destination
                target = link.get("uri") or (link.get("page"), str(link.get("to")), link.get("nameddest"))
                said.setdefault(target, []).append(" ".join(page.get_textbox(box).split()))
            problems += [
                f"page {page.number + 1}: a link reads {' '.join(words)!r}"
                for words in said.values() if _UNCLEAR_LINK.match(" ".join(words).strip())
            ]
    return problems


def target_problems(data: bytes) -> list[str]:
    """Links too small or too close to press (WCAG 2.5.8). A link with other words on its line is in a sentence.

    A link under 24 x 24 CSS pixels needs a circle that wide around its middle which meets no other link, and no
    other small link's circle.
    """
    problems = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for page in pdf:
            links = [(link.get("uri") or (link.get("page"), str(link.get("to"))), link["from"] * (96 / 72)) for link in page.get_links()]
            words = [(pymupdf.Rect(word[:4]) * (96 / 72), word[4]) for word in page.get_text("words")]
            small = [(to, box) for to, box in links if min(box.width, box.height) < 24]
            for to, box in small:
                middle = (box.tl + box.br) / 2
                in_a_sentence = any(
                    abs((other.y0 + other.y1) / 2 - middle.y) < box.height / 2 and re.search("[A-Za-z]{2}", text)
                    and not any((other.tl + other.br) / 2 in linked for _, linked in links)
                    for other, text in words
                )
                if in_a_sentence:
                    continue
                for other_to, other in links:
                    if other_to == to:
                        continue
                    nearest = pymupdf.Point(min(max(middle.x, other.x0), other.x1), min(max(middle.y, other.y0), other.y1))
                    other_small = min(other.width, other.height) < 24
                    if abs(middle - nearest) < 12 or (other_small and abs(middle - (other.tl + other.br) / 2) < 24):
                        problems.append(f"page {page.number + 1}: a {box.width:.0f} x {box.height:.0f} px link is too close to another")
                        break
    return problems


def _light(rgb) -> float:
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one, other) -> float:
    high, low = sorted((_light(one), _light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def contrast_problems(data: bytes) -> list[str]:
    """Text under 4.5:1, or under 3:1 when large, against the commonest color in its own box.

    The faint slanted watermark is left out. The title and the first line say "draft" in full contrast.
    """
    problems = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for page in pdf:
            shot = page.get_pixmap(dpi=72, colorspace=pymupdf.csRGB)
            for block in page.get_text("dict")["blocks"]:
                for span in (span for line in block.get("lines", ()) if abs(line["dir"][1]) < 0.01 for span in line["spans"]):
                    words = span["text"].strip()
                    box = pymupdf.IRect(span["bbox"]) & shot.irect
                    if not words or box.is_empty:
                        continue
                    back = Counter(shot.pixel(x, y) for x in range(box.x0, box.x1) for y in range(box.y0, box.y1)).most_common(1)[0][0]
                    ink = span["color"].to_bytes(3, "big")
                    alpha = span.get("alpha", 255) / 255
                    ink = [alpha * i + (1 - alpha) * b for i, b in zip(ink, back, strict=True)]
                    large = span["size"] >= 18 or (span["size"] >= 14 and span["flags"] & pymupdf.TEXT_FONT_BOLD)
                    ratio = contrast(ink, back)
                    if ratio < (3 if large else 4.5):
                        problems.append(f"page {page.number + 1}: {words[:40]!r} has {ratio:.2f}:1")
    return problems


def bookmark_problems(reader: PdfReader) -> list[str]:
    """A file of several pages needs a bookmark for each heading, on the heading's page."""
    if len(reader.pages) < 2:
        return []

    def destinations(items):
        for item in items:
            yield from destinations(item) if isinstance(item, list) else [reader.get_destination_page_number(item)]

    wanted = []
    for element, _, marks in elements(reader):
        if _HEADING.match(str(element.get("/S"))):
            # The text of a heading is often in a child of the heading element
            wanted.append(None)
        if wanted and wanted[-1] is None and marks:
            wanted[-1] = marks[0][0]

    marked = list(destinations(reader.outline))
    return [] if marked == wanted else [f"bookmarks go to pages {marked}, headings are on pages {wanted}"]


def field_problems(reader: PdfReader) -> list[str]:
    widgets = any(
        note.get_object().get("/Subtype") == "/Widget" for page in reader.pages for note in (page.get("/Annots") or [])
    )
    return ["the file has form fields"] if widgets or "/AcroForm" in reader.trailer["/Root"] else []


def header_problems(reader: PdfReader) -> list[str]:
    """A header cell that does not say whether it heads a row or a column."""
    def scope(element):
        attributes = element.get("/A")
        attributes = [] if attributes is None else attributes.get_object()
        attributes = attributes if isinstance(attributes, list) else [attributes]
        return any("/Scope" in a.get_object() for a in attributes)

    return ["a table header cell has no scope" for element, _, _ in elements(reader) if element.get("/S") == "/TH" and not scope(element)]


def structure_problems(data: bytes) -> list[str]:
    reader = PdfReader(io.BytesIO(data))
    return (
        order_problems(reader) + link_problems(data) + contrast_problems(data) + bookmark_problems(reader)
        + field_problems(reader) + header_problems(reader) + target_problems(data)
    )
