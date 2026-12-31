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

"""The parts of repairing and converting a PDF that read or write the file, run in a separate process with limits.

``separate_process.run_job`` starts it. Like document_worker.py, this file must not import the rest of the application.
"""
import base64
import html
import io
import logging
import re
from typing import Any

import pymupdf as fitz
from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

from ..pdf.check_report import is_placeholder_alt, is_placeholder_title
from ..pdf.check_tags import (
    LOOSE,
    NOT_IN_TREE,
    TAGGED,
    analyze_structure,
    drawings,
    left_out_of_tree,
    marks_on,
    redraw,
    table_needs_headers,
)
from ..pdf.check_worker import barely_typed_pages, image_only_pages, recognised_pages
from ..pdf.document_worker import serve
from ..text.words import counted

logger = logging.getLogger("pdf_repair_worker")

_MIN_SEARCHABLE_CHARS = 20
_MAX_EMBEDDED_IMAGE_BYTES = 600_000  # base64; leaves room for the text within the web version's size limit
_MAX_WEB_VERSION_PAGES = 500
_MAX_IMAGE_SIDE = 900
_MAX_TABLE_SCAN_PAGES = 60


def describe(data: bytes) -> tuple[dict[str, Any], bytes]:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        return {"encrypted": True, "pages": 0, "language": ""}, b""
    about = {
        "encrypted": False, "pages": len(reader.pages), "language": str(reader.root_object.get("/Lang") or ""),
        "title": _info_text(reader.metadata or {}, "/Title"),
    }
    if _is_signed(reader):
        about["signed"] = True
    return about, b""


def _is_signed(reader: PdfReader) -> bool:
    """Whether the file holds a digital signature, which any rewrite of the file would break."""
    root = reader.root_object
    if "/Perms" in root:
        return True
    acro = root.get("/AcroForm")
    form = acro.get_object() if acro is not None else None
    if not isinstance(form, DictionaryObject) or "/Fields" not in form:
        return False
    fields: Any = form["/Fields"]
    waiting: list[tuple[Any, str]] = [(field, "") for field in fields]
    seen: set[int] = set()
    while waiting:
        ref, inherited = waiting.pop()
        field = ref.get_object()
        number = getattr(ref, "idnum", None) or id(field)
        if number in seen or not isinstance(field, DictionaryObject):
            continue
        seen.add(number)
        kind = str(field.get("/FT") or inherited)
        if kind == "/Sig" and field.get("/V") is not None:  # an empty signature field has no value
            return True
        if "/Kids" in field:
            kids: Any = field["/Kids"]
            waiting += [(kid, kind) for kid in kids]
    return False


# ------------------------------------------------------------------ repairing


def _insert_hidden_text(page, text: str) -> bool:
    """Write all of ``text`` invisibly on the page, shrinking it until it fits. False if it never does."""
    rect = fitz.Rect(24, 24, max(100, page.rect.width - 24), max(100, page.rect.height - 24))
    for size in (8, 6, 5, 4, 3, 2, 1):
        # insert_textbox writes nothing and returns a negative number when the text overflows the box.
        # render_mode=3 is invisible, so the visual layout stays intact.
        if page.insert_textbox(rect, text, fontsize=size, fontname="helv", render_mode=3) >= 0:
            return True
    return False


def _insert_positioned_words(page, words: list[dict]) -> bool:
    """Write each recognised word invisibly where it appears, in reading order."""
    font = fitz.Font("helv")
    written = False
    for word in words:
        width, height = word["x1"] - word["x0"], word["y1"] - word["y0"]
        length = font.text_length(word["text"], fontsize=1)
        if width <= 0 or height <= 0 or length <= 0:
            continue
        size = max(1.0, height * 0.9)
        # OCR boxes are in the coordinates of the page as displayed; text is written unrotated
        start = fitz.Point(word["x0"], word["y1"] - height * 0.18)
        origin = start * page.derotation_matrix
        scale = max(0.1, min(10.0, width / (length * size)))
        rotation = page.rotation
        stretch = fitz.Matrix(scale, 1) if rotation in (0, 180) else fitz.Matrix(1, scale)
        page.insert_text(
            origin, word["text"] + " ", fontsize=size, fontname="helv", render_mode=3,
            rotate=rotation, morph=(origin, stretch),
        )
        written = True
    return written


def add_text_layer(
    data: bytes, pages_text: list[str], words: dict[str, list[dict]], add_to: list[int] | None = None
) -> tuple[dict[str, list[int]], bytes]:
    """Write recognised text invisibly on the pages that have none. ``words`` is by 0-based page number.

    ``add_to`` are the 1-based pages whose words come on top of a little typed text, such as a stamp, that stays.
    Answers with the 1-based pages that gained text and those whose text did not fit, and no PDF when none gained any.
    """
    added: list[int] = []
    missing: list[int] = []
    with fitz.open(stream=data, filetype="pdf") as doc:
        for idx, page in enumerate(doc.pages()):
            page_txt = (pages_text[idx] or "").strip() if idx < len(pages_text) else ""
            placed = words.get(str(idx))
            has_text = len((page.get_text("text") or "").strip()) >= _MIN_SEARCHABLE_CHARS
            if not page_txt or (not placed if idx + 1 in (add_to or []) else has_text):
                continue
            if _insert_positioned_words(page, placed) if placed else _insert_hidden_text(page, page_txt):
                added.append(idx + 1)
            else:
                missing.append(idx + 1)
        if not added:
            return {"added": [], "missing": missing}, b""
        out = doc.tobytes(deflate=True)

    # Report a page as searchable only if its text really can be read back
    with fitz.open(stream=out, filetype="pdf") as check:
        unreadable = [n for n in added if not (check[n - 1].get_text("text") or "").strip()]
    return {"added": [n for n in added if n not in unreadable], "missing": missing + unreadable}, out


_XMP_TITLE_RE = re.compile(r"<dc:title\b[^>]*>(.*?)</dc:title>", re.DOTALL)


def _set_xmp_title(root_obj: DictionaryObject, title: str) -> bool:
    """Set the title in the XMP metadata too: readers such as Acrobat show that one. True when it changed."""
    stream = root_obj.get("/Metadata")
    if stream is None:
        return False
    stream = stream.get_object()
    try:
        xml = stream.get_data().decode("utf-8")
        found = _XMP_TITLE_RE.search(xml)
        if not found or html.unescape(re.sub(r"<[^>]*>", "", found[1])).strip() == title:
            return False
        new = f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{html.escape(title)}</rdf:li></rdf:Alt></dc:title>'
        stream.set_data((xml[: found.start()] + new + xml[found.end():]).encode("utf-8"))
    except Exception:
        logger.warning("Could not set the title in the XMP metadata", exc_info=True)
        return False
    return True


def _info_text(meta: dict, key: str) -> str:
    """A text entry of the document information. An entry can be null, which is not the text "NullObject"."""
    value = meta.get(key)
    return value.strip() if isinstance(value, str) else ""


def _set_title(reader: PdfReader, writer: PdfWriter, title: str, fallback: str) -> tuple[str, list[str]]:
    """``title`` replaces what the file has; ``fallback`` only fills in for a missing or placeholder title."""
    existing_meta: dict = reader.metadata or {}
    kept = _info_text(existing_meta, "/Title")
    if fallback.strip() and is_placeholder_title(kept):
        kept = ""
    clean_title = title.strip() or kept or fallback.strip() or "Municipal Document"
    current_title = _info_text(existing_meta, "/Title")
    meta_updates: dict[str, str] = {"/Title": clean_title}
    for key in ("/Author", "/Subject", "/Creator"):
        val = _info_text(existing_meta, key)
        if val:
            meta_updates[key] = val
    writer.add_metadata(meta_updates)
    if _set_xmp_title(writer._root_object, clean_title) or clean_title != current_title:
        return clean_title, [f'Set document /Title to "{clean_title}"']
    return clean_title, []


def _set_language(root_obj: DictionaryObject, language: str) -> list[str]:
    clean_lang = language.strip()
    existing_lang = str(root_obj.get("/Lang") or "").strip()
    if clean_lang and clean_lang != existing_lang:
        root_obj[NameObject("/Lang")] = TextStringObject(clean_lang)
        return [f'Set document language /Lang to "{clean_lang}"']
    return []


def _show_title_in_window(root_obj: DictionaryObject) -> list[str]:
    vp = root_obj.get("/ViewerPreferences")
    if vp is not None and hasattr(vp, "get_object"):
        vp = vp.get_object()
    vp_dict = vp if isinstance(vp, DictionaryObject) else DictionaryObject()
    if vp_dict.get("/DisplayDocTitle"):
        return []
    vp_dict[NameObject("/DisplayDocTitle")] = BooleanObject(True)
    root_obj[NameObject("/ViewerPreferences")] = vp_dict
    return ["Enabled DisplayDocTitle window preference"]


def update_details(data: bytes, title: str, language: str, fallback_title: str = "") -> tuple[dict[str, Any], bytes]:
    """Set the title, window preference and, when given, the language. Answers with the title and what was done.

    A language is never guessed, and no bookmarks are added: one for every page number raised the score and helped
    nobody find anything. ``actions`` is empty when nothing in the file had to change.
    """
    reader = PdfReader(io.BytesIO(data))
    # Clone the whole document: append() copies pages only and would drop its tags and language
    writer = PdfWriter(clone_from=reader)
    clean_title, actions = _set_title(reader, writer, title, fallback_title)
    actions += _set_language(writer._root_object, language)
    actions += _show_title_in_window(writer._root_object)
    out_buf = io.BytesIO()
    writer.write(out_buf)
    return {"title": clean_title, "actions": actions}, out_buf.getvalue()


# ------------------------------------------------------------------ converting


def _meaningful_images(page) -> int:
    """Raster pictures big enough to carry information (not rules, bullets or spacers)."""
    area = abs(page.rect.width * page.rect.height) or 1
    count = 0
    for info in page.get_image_info():
        box = fitz.Rect(info["bbox"])
        if box.width >= 32 and box.height >= 32 and abs(box.get_area()) / area > 0.005:
            count += 1
    return count


def _figures_by_page(figures: list[dict]) -> dict[int, list[dict]]:
    """Grouped once, so a document with very many figures is not searched again for every page."""
    grouped: dict[int, list[dict]] = {}
    for figure in figures:
        grouped.setdefault(figure["page"], []).append(figure)
    return grouped


def _drops_text(pdf_bytes: bytes, reader: PdfReader, structure: dict[str, Any], number: int) -> bool:
    """Whether the conversion leaves out marked text of this page because the tag tree does not refer to it."""
    page = reader.pages[number - 1]
    contents = page.get_contents()
    if contents is None:
        return False
    states = {state for _, _, state, _ in drawings(contents.get_data(), page.get("/Resources"), marks_on(structure, number))}
    if NOT_IN_TREE not in states:
        return False
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:  # opened again: looking changes it
        return left_out_of_tree(doc, number, reader, structure)


def _tagged_page_gaps(number: int, figures: list[dict], images: int) -> list[tuple[str, str]]:
    """What the pictures of a tagged page leave out, going by the figures its tags describe."""
    found: list[tuple[str, str]] = []
    described = [f for f in figures if f["alt"] and not is_placeholder_alt(f["alt"])]
    if len(figures) > len(described):
        found.append((f"figures-{number}",
                      f"Page {number}: {counted(len(figures) - len(described), 'image has', 'images have')} no usable description. Add each with a description."))
    if len(described) > images:
        found.append((f"drawings-{number}",
                      f"Page {number}: a chart or drawing was not copied. Check that its description says what it shows."))
    if images > len(figures):
        found.append((f"images-{number}", f"Page {number}: an image outside the tags was not converted."))
    return found


def _untagged_page_gaps(number: int, page, images: int) -> list[tuple[str, str]]:
    """The pictures and ruled tables that page text alone does not carry over."""
    found: list[tuple[str, str]] = []
    if images:
        found.append((f"images-{number}",
                      f"Page {number}: {counted(images, 'image was', 'images were')} not converted. Add each with a description, or confirm that it is decoration."))
    if number <= _MAX_TABLE_SCAN_PAGES and page.get_drawings():
        try:
            tables = [t for t in page.find_tables(strategy="lines_strict").tables if t.row_count >= 2 and t.col_count >= 2]
        except Exception:
            logger.debug("Could not find tables on a page", exc_info=True)
            tables = []
        if tables:
            found.append((f"tables-{number}", f"Page {number}: {counted(len(tables), 'table was', 'tables were')} not converted. Rebuild each with header cells."))
    return found


def _page_gaps(pdf_bytes: bytes, reader: PdfReader, structure: dict[str, Any] | None, pictures: set[int]) -> list[tuple[str, str]]:
    """What is left out page by page. ``structure`` is None for a file without usable tags."""
    found: list[tuple[str, str]] = []
    by_page = _figures_by_page(structure["figures"]) if structure else {}
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            if number in pictures:
                continue
            images = _meaningful_images(page)
            if structure:
                if _drops_text(pdf_bytes, reader, structure, number):
                    found.append((f"untagged-{number}",
                                  f"Page {number}: some text is not in the document's tags and was left out. Add it if it matters."))
                found += _tagged_page_gaps(number, by_page.get(number, []), images)
            else:
                found += _untagged_page_gaps(number, page, images)
    return found


def source_gaps(pdf_bytes: bytes) -> list[dict[str, str]]:
    """What a web version cannot be trusted to carry over, for a person to handle one by one.

    Computed from the file alone (no OCR), so conversion and approval always agree.
    """

    reader = PdfReader(io.BytesIO(pdf_bytes))
    if reader.is_encrypted:
        return []
    if len(reader.pages) > _MAX_WEB_VERSION_PAGES:
        message = f"The PDF has more than {_MAX_WEB_VERSION_PAGES} pages. Compare the whole web version with it by hand."
        return [{"id": "too-long", "message": message}]
    root = reader.root_object
    tagged = "/StructTreeRoot" in root
    structure: dict[str, Any] = analyze_structure(reader) if tagged else {"content_refs": 0, "figures": [], "tables": []}
    tagged = tagged and bool(structure["content_refs"])
    # A picture stays one after a repair hid recognised text behind it
    pictures = {*image_only_pages(pdf_bytes)[0], *recognised_pages(pdf_bytes)}
    if not tagged:
        pictures.update(barely_typed_pages(pdf_bytes))  # a scan with a typed stamp: its words are in the picture
    found = [
        (f"page-{number}", f"Page {number} is a picture. Check that all of its text and images are in the web version.")
        for number in sorted(pictures)
    ]
    found += _page_gaps(pdf_bytes, reader, structure if tagged else None, pictures)
    if tagged:
        for index, table in enumerate(structure["tables"], 1):
            if not table["headers"] and table_needs_headers(table):
                found.append((f"table-{index}", f"Page {table['page'] or '?'}: a table has no header cells. Mark its header cells."))
    return [{"id": gap_id, "message": message} for gap_id, message in found]


def _data_image(block: dict, budget: list[int]) -> str:
    """A downscaled JPEG data URI for an image block, or '' when it cannot be embedded."""
    try:
        pix = fitz.Pixmap(block["image"])
        if pix.alpha or (pix.colorspace and pix.colorspace.n not in (1, 3)):
            pix = fitz.Pixmap(fitz.csRGB, pix, 0) if pix.alpha else fitz.Pixmap(fitz.csRGB, pix)
        while max(pix.width, pix.height) > _MAX_IMAGE_SIDE:
            pix.shrink(1)
        data = base64.b64encode(pix.tobytes("jpeg", jpg_quality=75)).decode("ascii")
    except Exception:
        logger.debug("Could not copy an image from the PDF", exc_info=True)
        return ""
    if len(data) > budget[0]:
        return ""
    budget[0] -= len(data)
    return f"data:image/jpeg;base64,{data}"


def _block_text(block: dict) -> str:
    out = ""
    for line in block.get("lines", []):
        text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
        if not text:
            continue
        out = out[:-1] + text if out.endswith("-") and text[:1].islower() else f"{out} {text}".strip()
    return out


def _plain_of(block: dict) -> str:
    if block.get("type") == 0:
        return _block_text(block)
    return " ".join(t for t in (_plain_of(b) for b in block.get("blocks", [])) if t)


def _text_boxes(block: dict) -> list[tuple[float, float, float, float]]:
    if block.get("type") == 0:
        return [line["bbox"] for line in block.get("lines", [])]
    return [box for child in block.get("blocks", []) for box in _text_boxes(child)]


def _link_address(block: dict, links: list[tuple[Any, str]]) -> str:
    """Where a Link element leads: the web or email address of the link that covers most of its text."""
    covered: dict[str, float] = {}
    for box in _text_boxes(block):
        for area, address in links:
            overlap = fitz.Rect(box) & area
            if not overlap.is_empty:
                covered[address] = covered.get(address, 0.0) + overlap.get_area()
    return max(covered, key=lambda address: covered[address]) if covered else ""


def _std_role(block: dict) -> str:
    return str(block.get("std") or block.get("raw") or "")


def _heading_level(tagged: int, above: list[int]) -> int:
    """The web version's level for a heading, so that no level is skipped. The page title is the only h1.

    ``above`` holds the PDF levels of the headings that this one comes under, and is updated.
    """
    while above and above[-1] >= tagged:
        above.pop()
    above.append(tagged)
    return min(6, len(above) + 1)


def _inner_html(children: list[dict], ctx: dict) -> str:
    return " ".join(part for part in (_tagged_block_html(c, ctx) for c in children) if part).strip()


def _link_html(block: dict, ctx: dict) -> str:
    address = _link_address(block, ctx["links"])
    ctx["in_link"] = bool(address)
    body = _inner_html(block.get("blocks", []), ctx)
    ctx["in_link"] = False
    return f'<a href="{html.escape(address, quote=True)}">{body}</a>' if address and body else body


def _figure_html(children: list[dict], ctx: dict) -> str:
    alts = ctx["alts"]
    alt = alts.pop(0) if alts else ""
    image = next((c for c in children if c.get("type") == 1), None)
    if image is None and ctx["images"]:
        image = ctx["images"].pop(0)
    elif image is not None and image in ctx["images"]:
        ctx["images"].remove(image)
    src = _data_image(image, ctx["budget"]) if image and alt else ""
    if src:
        return f'<figure><img src="{src}" alt="{html.escape(alt, quote=True)}"></figure>'
    label = html.escape(alt) if alt else "no description"
    return f"<figure><figcaption>Image not copied: {label}</figcaption></figure>"


def _list_html(children: list[dict], ctx: dict) -> str:
    items = [c for c in children if c.get("type") == 2 and _std_role(c) == "LI"]
    labels = [_plain_of(g) for i in items for g in i.get("blocks", []) if _std_role(g) == "Lbl"]
    tag = "ol" if labels and all(re.match(r"^\(?[0-9A-Za-z]{1,4}[.)]", x.strip()) for x in labels) else "ul"
    body = _inner_html(children, ctx)
    return f"<{tag}>{body}</{tag}>" if body else ""


def _list_item_html(children: list[dict], ctx: dict) -> str:
    parts = [_tagged_block_html(c, ctx) for c in children if _std_role(c) != "Lbl" or c.get("type") != 2]
    body = " ".join(p for p in parts if p)
    return f"<li>{body}</li>" if body else ""


def _table_row_html(children: list[dict], ctx: dict) -> str:
    cells = []
    for child in children:
        cell = _std_role(child)
        if cell not in ("TH", "TD"):
            continue
        text = _tagged_block_html(child, ctx)
        if cell == "TH":
            cells.append(f'<th scope="{ctx["scope"]}">{text}</th>')
        else:
            cells.append(f"<td>{text}</td>")
    return f"<tr>{''.join(cells)}</tr>" if cells else ""


def _table_html(children: list[dict], ctx: dict) -> str:
    previous = ctx["scope"]
    rows = [c for c in children if _std_role(c) == "TR"]
    parts = []
    for child in children:
        child_role = _std_role(child)
        if child_role in ("THead", "TBody", "TFoot"):
            ctx["scope"] = "col" if child_role == "THead" else "row"
        elif child_role == "TR":
            first = rows and child is rows[0]
            all_headers = all(_std_role(c) == "TH" for c in child.get("blocks", []) if c.get("type") == 2)
            ctx["scope"] = "col" if first and all_headers else "row"
        parts.append(_tagged_block_html(child, ctx))
    ctx["scope"] = previous
    body = "".join(parts)
    return f"<table>{body}</table>" if body else ""


_ROLE_HTML = {"Figure": _figure_html, "L": _list_html, "LI": _list_item_html, "TR": _table_row_html, "Table": _table_html}
_ROLE_WRAPPERS = {"P": "p", "THead": "thead", "TBody": "tbody", "TFoot": "tfoot", "Caption": "caption", "BlockQuote": "blockquote"}


def _tagged_block_html(block: dict, ctx: dict) -> str:
    """HTML for one MuPDF structure or text block, keeping the roles the PDF's tags give."""
    if block.get("type") == 0:
        return html.escape(_block_text(block))
    if block.get("type") == 1:
        return ""
    role = _std_role(block)
    children = block.get("blocks", [])
    if role == "Link" and not ctx["in_link"]:
        return _link_html(block, ctx)
    if role in _ROLE_HTML:
        return _ROLE_HTML[role](children, ctx)
    body = _inner_html(children, ctx)
    if not body:
        return ""
    if role in ("H", "Title") or re.fullmatch(r"H[1-6]", role):
        level = _heading_level(int(role[1]) if role[1:].isdigit() else 1, ctx["headings"])
        return f"<h{level}>{body}</h{level}>"
    wrapper = _ROLE_WRAPPERS.get(role)
    return f"<{wrapper}>{body}</{wrapper}>" if wrapper else body


def _tagged_body_html(pdf_bytes: bytes) -> str:
    """The document rebuilt from its tag tree, or '' when there is no usable tree."""

    reader = PdfReader(io.BytesIO(pdf_bytes))
    if "/StructTreeRoot" not in reader.root_object:
        return ""
    structure = analyze_structure(reader)
    if not structure["content_refs"]:
        return ""
    budget = [_MAX_EMBEDDED_IMAGE_BYTES]
    by_page = _figures_by_page(structure["figures"])
    parts: list[str] = []
    headings: list[int] = []  # carried from page to page
    flags = fitz.TEXTFLAGS_DICT | fitz.TEXT_COLLECT_STRUCTURE
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number in range(1, len(doc) + 1):
            # Running headers and footers, and text that the tags do not refer to, are not part of the document's text
            page = redraw(doc, number, reader, structure, frozenset({TAGGED, LOOSE}))
            blocks = page.get_text("dict", flags=flags).get("blocks", [])
            ctx: dict[str, Any] = {
                "alts": [(f["alt"] or "").strip() for f in by_page.get(number, [])],
                "images": [b for b in page.get_text("dict").get("blocks", []) if b.get("type") == 1],
                "scope": "col",
                "headings": headings,
                "budget": budget,
                "in_link": False,
                "links": [
                    (link["from"], link["uri"]) for link in page.get_links()
                    if re.match(r"(?:https?://|mailto:)", link.get("uri") or "", re.IGNORECASE)
                ],
            }
            # Text outside every tag is kept as a paragraph rather than lost
            for block in blocks:
                if re.fullmatch(r"Page \d+( of \d+)?", _plain_of(block).strip()):
                    continue  # a running page number, not content
                part = _tagged_block_html(block, ctx)
                if not part:
                    continue
                parts.append(part if block.get("type") == 2 else f"<p>{part}</p>")
            for alt in ctx["alts"]:  # figures with nothing for the page text to report (vector drawings)
                label = html.escape(alt) if alt else "no description"
                parts.append(f"<figure><figcaption>Image not copied: {label}</figcaption></figure>")
    return re.sub(r"<p>\s*(<figure>(?:(?!</figure>).)*</figure>)\s*</p>", r"\1", "\n".join(parts), flags=re.S)


if __name__ == "__main__":
    serve({
        "describe": describe,
        "add_text_layer": add_text_layer,
        "update_details": update_details,
        "source_gaps": lambda data: (source_gaps(data), b""),
        "tagged_body_html": lambda data: (_tagged_body_html(data), b""),
    })
