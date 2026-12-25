"""The links of a PDF in the order its tags give, and copies of it that show where the keyboard went.

Three copies are made of each file. In "marked", each link opens its own address on a server here, so that
pressing Enter says which link had the focus. In "targets", a colored square sits where each link inside the
file leads. In "pages", a colored square sits at the top and foot of every page. The tags and the order of the
annotations are not touched.
"""
from __future__ import annotations

import pathlib
from typing import Any

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, StreamObject, TextStringObject

SERVER = "http://127.0.0.1:8765"
SQUARE = 12  # points
# Colors that no DocketHall page uses, far enough apart to tell on a screenshot
COLORS = [c for c in ((r, g, b) for r in (0, 128, 255) for g in (0, 128, 255) for b in (0, 128, 255))
          if len(set(c)) > 1]


def _walk(element: Any, found: list, seen: set) -> None:
    """Every annotation reference the structure tree holds, in reading order, once each."""
    element = element.get_object() if hasattr(element, "get_object") else element
    if isinstance(element, ArrayObject):
        for kid in element:
            _walk(kid, found, seen)
        return
    if not isinstance(element, DictionaryObject):
        return
    if element.get("/Type") == "/OBJR":
        ref = element.raw_get("/Obj")
        if ref.idnum not in seen:
            seen.add(ref.idnum)
            found.append(ref.idnum)
        return
    if "/K" in element:
        _walk(element["/K"], found, seen)


def _target(reader: PdfReader, annot: DictionaryObject) -> dict[str, Any] | None:
    """Where a link leads, or None if it leads nowhere that can be found."""
    action = annot.get("/A")
    action = action.get_object() if action is not None else None
    if action is not None and action.get("/S") == "/URI":
        address = str(action.get("/URI", ""))
        return {"uri": address} if address.startswith(("http:", "https:", "mailto:", "tel:")) else None
    dest = annot.get("/Dest") if action is None else action.get("/D") if action.get("/S") == "/GoTo" else None
    if dest is None:
        return None
    if isinstance(dest, str):
        named = reader.named_destinations.get(str(dest))
        if named is None:
            return None
        number = reader.get_destination_page_number(named)
        return None if number is None or number < 0 else {"page": number, "y": float(named.top or 0)}
    dest = dest.get_object()
    pages = [page.indirect_reference.idnum for page in reader.pages]
    first = dest.raw_get(0) if len(dest) else None
    if first is None or getattr(first, "idnum", None) not in pages:
        return None
    number = pages.index(first.idnum)
    top = float(dest[3]) if len(dest) > 3 and dest[1] == "/XYZ" and dest[3] is not None else float(reader.pages[number].mediabox.top)
    return {"page": number, "y": top}


def links(path: pathlib.Path) -> tuple[list[dict[str, Any]], list[str]]:
    """The link annotations in tag order, and what else in the file could take the keyboard's focus."""
    reader = PdfReader(path)
    on_page: dict[int, tuple[int, DictionaryObject, int]] = {}
    other: list[str] = []
    for number, page in enumerate(reader.pages):
        for index, ref in enumerate(page.get("/Annots") or []):
            annot = ref.get_object()
            if annot.get("/Subtype") == "/Link":
                on_page[ref.idnum] = (number, annot, index)
            else:
                other.append(f"{annot.get('/Subtype')} on page {number + 1}")
    order: list[int] = []
    root = reader.trailer["/Root"]
    if "/StructTreeRoot" in root:
        _walk(root["/StructTreeRoot"], order, set())
    for idnum in order:
        if idnum not in on_page:
            annot = reader.get_object(idnum)
            if annot is not None and annot.get("/Subtype") == "/Link":
                on_page[idnum] = (0, annot, None)
    found = []
    # A link that the tags leave out is still listed, at the end, and said to be left out
    for idnum in [i for i in order if i in on_page] + [i for i in on_page if i not in order]:
        number, annot, index = on_page[idnum]
        x0, y0, x1, y1 = (float(v) for v in annot["/Rect"])
        found.append({"id": idnum, "page": number, "index": index, "tagged": idnum in order,
                      "at": (number, -round(max(y0, y1)), round(min(x0, x1))),
                      "width": abs(x1 - x0), "height": abs(y1 - y0), "target": _target(reader, annot)})
    return found, other


def _draw(writer: PdfWriter, page: Any, squares: list[tuple[float, float, tuple[int, int, int]]]) -> None:
    """Colored squares drawn over the page, after its own content."""
    def stream(text: str) -> Any:
        made = StreamObject()
        made.set_data(text.encode())
        return writer._add_object(made)

    drawn = "".join(f"{r / 255:.3f} {g / 255:.3f} {b / 255:.3f} rg {x:.1f} {y:.1f} {SQUARE} {SQUARE} re f\n"
                    for x, y, (r, g, b) in squares)
    old = page.raw_get("/Contents") if "/Contents" in page else ArrayObject()
    resolved = old.get_object()
    parts = list(resolved) if isinstance(resolved, ArrayObject) else [old]
    page[NameObject("/Contents")] = ArrayObject([stream("q\n"), *parts, stream(f"\nQ\nq\n{drawn}Q\n")])


def _writer(path: pathlib.Path) -> PdfWriter:
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(path))
    return writer


def make(path: pathlib.Path, out: pathlib.Path, found: list[dict[str, Any]], cropped: bool = False) -> None:
    """Writes <out>/<name>.marked.pdf, .targets.pdf and .pages.pdf.

    ``cropped`` plants a fault for the scrolling check: each page's foot, with its square, is cut off.
    """
    name = path.stem
    marked = _writer(path)
    # By page and place in its list: a copy numbers its objects anew. A link that leads nowhere is left as it
    # is, so that pressing Enter on it does nothing.
    for number, link in enumerate(found):
        if link["target"] is None or link["index"] is None:
            continue
        annot = marked.pages[link["page"]]["/Annots"][link["index"]].get_object()
        annot.pop("/Dest", None)
        annot[NameObject("/A")] = DictionaryObject({NameObject("/S"): NameObject("/URI"),
                                                    NameObject("/URI"): TextStringObject(f"{SERVER}/L{number}")})
    marked.write(out / f"{name}.marked.pdf")

    targets = _writer(path)
    wanted: dict[int, list] = {}
    for number, link in enumerate(found):
        spot = link["target"]
        if spot and "page" in spot:
            box = targets.pages[spot["page"]].mediabox
            y = max(float(box.bottom), min(spot["y"], float(box.top)) - SQUARE - 1)
            wanted.setdefault(spot["page"], []).append((float(box.left) + 2 + (SQUARE + 2) * (number % 2), y, COLORS[number]))
    for number, squares in wanted.items():
        _draw(targets, targets.pages[number], squares)
    targets.write(out / f"{name}.targets.pdf")

    pages = _writer(path)
    for number, page in enumerate(pages.pages):
        box = page.mediabox
        x = float(box.left) + 2
        _draw(pages, page, [(x, float(box.top) - SQUARE - 2, COLORS[2 * number % len(COLORS)]),
                            (x, float(box.bottom) + 2, COLORS[(2 * number + 1) % len(COLORS)])])
        if cropped:
            page.cropbox.lower_left = (float(box.left), float(box.bottom) + 60)
    pages.write(out / f"{name}.pages.pdf")
