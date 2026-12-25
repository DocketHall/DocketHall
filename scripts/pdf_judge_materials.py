"""What the AI judge is shown of one PDF, and the fingerprint that ties its answers to what it saw.

The description holds what a screen reader is told: the title, the language, the bookmarks, the tag tree in
reading order, the links and the pictures. It also holds the colors and sizes that are hard to tell from a
picture of a page. Each page is drawn as a PNG, and once more at twice the size for the zoom criterion.
Needs PyMuPDF and pypdf, which the API's test image has.
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import sys

import pymupdf
from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "api"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
from tests.support import pdf_structure as structure  # noqa: E402

CSS_PX = 96 / 72  # one point of a PDF at 100% zoom
# What differs between two sets of samples made from the same code: random names, numbers, dates and codes
_CHANGING = (
    (re.compile(r"\b[0-9A-Fa-f]*\d[0-9A-Fa-f]*\b|\b[0-9A-F]{6,}\b"), "#"),
    (re.compile(r"\b[A-Z]{2,5}-\d[\w-]*"), "#"),
    (re.compile(r"\d+"), "#"),
    (re.compile(r"\b(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)([a-z]*)\b"), "#"),
    (re.compile(r"\b(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b|\b[AP]M\b"), "#"),
)


def steady(text: str) -> str:
    for pattern, with_what in _CHANGING:
        text = pattern.sub(with_what, text)
    return " ".join(text.split())


def _marked_words(reader: PdfReader, path: pathlib.Path) -> dict[tuple[int, int], str]:
    """The words of each piece of marked content, as PyMuPDF reads them."""
    positions = structure.mark_positions(reader)
    words: dict[tuple[int, int], str] = {}
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf):
            starts = sorted(((x, y, mcid) for (on, mcid), (x, y) in positions.items() if on == number), key=lambda s: s[2])
            height = page.rect.height
            # Letter by letter: PyMuPDF joins neighbors in one style, which may belong to two tags
            letters = (c for b in page.get_text("rawdict")["blocks"] for line in b.get("lines", ()) for span in line["spans"] for c in span["chars"])
            for letter in letters:
                x, y = letter["origin"][0], height - letter["origin"][1]
                near = [s for s in starts if abs(s[1] - y) < 1.5 and s[0] <= x + 1.5]
                if near:
                    key = (number, max(near)[2])
                    words[key] = words.get(key, "") + letter["c"]
    return words


def _attributes(element) -> str:
    said = []
    if "/Alt" in element:
        said.append(f'alt="{element["/Alt"]}"')
    if "/Lang" in element:
        said.append(f"lang={element['/Lang']}")
    if "/ActualText" in element:
        said.append(f'actual="{element["/ActualText"]}"')
    found = element.get("/A")
    found = [] if found is None else found.get_object()
    for attributes in found if isinstance(found, list) else [found]:
        attributes = attributes.get_object()
        said += [f"{name[1:]}={attributes[name]}" for name in ("/Scope", "/ColSpan", "/RowSpan") if name in attributes]
    return " ".join(said)


def _tree(path: pathlib.Path) -> list[str]:
    reader = PdfReader(path)
    words = _marked_words(reader, path)
    lines = []
    for element, above, marks in structure.elements(reader):
        role = str(element.get("/S") or "/Root").lstrip("/")
        said = " ".join(words.get(mark, "") for mark in marks).strip()
        page = f"[p{marks[0][0] + 1}] " if marks else ""
        lines.append(f"{'  ' * len(above)}{role} {_attributes(element)} {page}{said!r}".rstrip(" '") if said else
                     f"{'  ' * len(above)}{role} {_attributes(element)}".rstrip())
    return lines


def _outline(reader: PdfReader, items, depth=0) -> list[str]:
    lines = []
    for item in items:
        if isinstance(item, list):
            lines += _outline(reader, item, depth + 1)
        else:
            lines.append(f"{'  ' * depth}{item.title} (page {reader.get_destination_page_number(item) + 1})")
    return lines


def _colors(pdf: pymupdf.Document) -> list[str]:
    """Each color of text and of lines and boxes, with its contrast against white."""
    text: dict[str, str] = {}
    drawn: dict[str, int] = {}
    for page in pdf:
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", ()):
                for span in line["spans"]:
                    text.setdefault(f"#{span['color']:06x}", span["text"].strip()[:30])
        for shape in page.get_drawings():
            for part in ("color", "fill"):
                if shape.get(part):
                    name = "#" + "".join(f"{round(v * 255):02x}" for v in shape[part])
                    drawn[name] = drawn.get(name, 0) + 1

    def ratio(name: str) -> str:
        return f"{structure.contrast(bytes.fromhex(name[1:]), (255, 255, 255)):.2f}:1 on white"

    return (
        [f"text {name} ({ratio(name)}), for example {words!r}" for name, words in sorted(text.items())]
        + [f"line or fill {name} ({ratio(name)}), used {count} times" for name, count in sorted(drawn.items())]
    )


def describe(path: pathlib.Path) -> str:
    reader = PdfReader(path)
    links, pictures = [], []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            for link in page.get_links():
                box = link["from"]
                target = link.get("uri") or f"page {link.get('page', 0) + 1} of this file"
                links.append(
                    f"page {page.number + 1}: {' '.join(page.get_textbox(box + (1, 1, -1, -1)).split())!r} goes to {target}; "
                    f"{box.width * CSS_PX:.0f} x {box.height * CSS_PX:.0f} CSS px, left {box.x0 * CSS_PX:.0f}, top {box.y0 * CSS_PX:.0f}"
                )
            pictures += [
                f"page {page.number + 1}: {i['width']} x {i['height']} pixels, shown {(i['bbox'][2] - i['bbox'][0]) * CSS_PX:.0f} CSS px wide"
                for i in page.get_image_info()
            ]
        colors = _colors(pdf)
        head = [f"Title: {pdf.metadata.get('title')!r}", f"Language: {reader.trailer['/Root'].get('/Lang')}", f"Pages: {pdf.page_count}"]
    return "\n".join([
        *head, "", "BOOKMARKS", *_outline(reader, reader.outline), "", "TAGS IN READING ORDER", *_tree(path), "",
        "LINKS (size at 100% zoom)", *(links or ["none"]), "", "PICTURES PLACED AS IMAGES", *(pictures or ["none"]), "",
        "COLORS", *colors,
    ]) + "\n"


def _shape(element, words: dict[tuple[int, int], str], marks_of: dict[int, list], kids_of: dict[int, list]) -> str:
    """One element and what is in it, without what differs between two runs: where lines break and how table rows sort."""
    role = str(element.get("/S") or "/Root").lstrip("/")
    text = "".join(words.get(mark, "") for mark in marks_of[id(element)])
    below = "".join if role != "TBody" else (lambda parts: "".join(sorted(parts, key=steady)))
    inner = text + below([_shape(kid, words, marks_of, kids_of) for kid in kids_of[id(element)]])
    return inner if role in ("Span", "NonStruct") else f"<{role} {_attributes(element)}>{inner}</{role}>"


def fingerprint(path: pathlib.Path) -> str:
    """The same for two samples of one kind made by the same code. It ties a judge's answers to what it was shown."""
    reader = PdfReader(path)
    words = _marked_words(reader, path)
    marks_of: dict[int, list] = {}
    kids_of: dict[int, list] = {}
    parents: list = []
    for element, above, marks in structure.elements(reader):
        marks_of[id(element)], kids_of[id(element)] = marks, []
        if above:
            kids_of[id(parents[len(above) - 1])].append(element)
        parents[len(above):] = [element]
    with pymupdf.open(path) as pdf:
        head = f"{pdf.metadata.get('title')} {reader.trailer['/Root'].get('/Lang')}"
        colors = sorted({line.split(" (")[0] for line in _colors(pdf)})
        links = sorted(steady(" ".join(page.get_textbox(link["from"] + (1, 1, -1, -1)).split())) for page in pdf for link in page.get_links())
    said = "\n".join([steady(head), steady(_shape(parents[0], words, marks_of, kids_of)), *colors, *links])
    # Spaces go too: where a line breaks depends on how wide a random name is
    return hashlib.sha256("".join(said.split()).encode()).hexdigest()[:16]


def draw(path: pathlib.Path, out: pathlib.Path, name: str) -> list[str]:
    """Each page at 100 dots an inch, and at twice that for zoom. Returns the file names."""
    made = []
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf, 1):
            for dpi, ending in ((96, ""), (192, "-zoom200")):
                made.append(f"{name}-p{number}{ending}.png")
                page.get_pixmap(dpi=dpi).save(out / made[-1])
    return made
