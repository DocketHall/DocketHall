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

"""Turns HTML into a tagged PDF. A long document is typeset in a process of its own.

A packet of a few hundred pages takes about a gigabyte. In the web server's own process, two at once took
the whole site down. In a process of its own, running out of memory ends that one PDF.
"""

import contextlib
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import unicodedata

from fastapi import HTTPException

from ..render_limits import RenderFailed

logger = logging.getLogger(__name__)

# About 60 pages of text, or one photo. Starting a process takes about a second, so shorter ones stay here.
LONG_HTML_CHARS = 250_000
# Each part takes time to lay out however little it holds, so a table of empty cells is long too.
MANY_HTML_TAGS = 6_000
_MAX_HTML_BYTES = 200 * 1024 * 1024
# Under the 300 seconds that nginx waits for an answer.
_LONGEST_SECONDS = 240
_WAIT_SECONDS = 30
_one_at_a_time = threading.BoundedSemaphore(1)


# Unicode Mathematical Alphanumeric Symbols (U+1D400..U+1D7FF) and letterlike
# italic/script characters (e.g. U+210E Planck constant 'ℎ' -> 'h') are not
# present in Liberation Sans and cause veraPDF ISO 14289-1:2014 7.21.8 (.notdef)
# failures plus poor screen-reader pronunciation.
_MATH_STYLE_RE = re.compile(r"[\u2100-\u214f\U0001d400-\U0001d7ff]")


def normalize_pdf_text(text: str) -> str:
    """Normalize mathematical-styled Unicode letters/digits to plain glyphs."""
    if not text or not _MATH_STYLE_RE.search(text):
        return text

    def _repl(match: re.Match[str]) -> str:
        ch = match.group(0)
        norm = unicodedata.normalize("NFKC", ch)
        return norm if norm.isascii() and norm.isalnum() else ch

    return _MATH_STYLE_RE.sub(_repl, text)


def restricted_weasyprint_url_fetcher(url: str, *args, **kwargs):
    """Allow only inline data:image/ URIs during WeasyPrint PDF rendering; block file:// and network fetches."""
    clean = str(url or "").strip()
    if clean.lower().startswith("data:image/"):
        # Imported here: slow to load.
        from weasyprint import URLFetcher
        return URLFetcher(allowed_protocols=("data",)).fetch(clean, *args, **kwargs)
    raise ValueError(f"Blocked external or file URL in PDF rendering: {clean[:80]}")


restricted_weasyprint_url_fetcher._fail_on_errors = False  # type: ignore[attr-defined]  # a WeasyPrint setting that a function object does not declare


def minimal_env(*more: str) -> dict[str, str]:
    """For a separate process: only what finding Python's packages and the fonts needs, and ``more``. No passwords."""
    names = ("PATH", "LD_LIBRARY_PATH", "LANG", "HOME", "XDG_CACHE_HOME", *more)
    return {k: os.environ[k] for k in names if k in os.environ}


def _structure_objects(pdf) -> dict[int, dict]:
    """The tag tree's elements by object number, from its root down. An element that is in no parent's list is left out."""
    found: dict[int, dict] = {}
    waiting = [pdf.catalog["StructTreeRoot"]]
    while waiting:
        kid = waiting.pop()
        if not isinstance(kid, bytes):  # a number: marked content, not an element
            continue
        number = int(kid.split()[0])
        element = pdf.objects[number]
        if number not in found and isinstance(element, dict):
            found[number] = element
            waiting.extend(element.get("K", ()))
    return found


def _add_header_scopes(elements: dict[int, dict]) -> None:
    """Say on every header cell whether it heads its column or its row. WeasyPrint does not write it."""
    def parent_of(element: dict) -> dict:
        return elements.get(int(element["P"].split()[0]), {})

    for element in elements.values():
        if element.get("S") != "/TH" or "A" not in element:
            continue
        row = parent_of(element)
        cells = [elements[int(k.split()[0])].get("S") for k in row.get("K", ()) if isinstance(k, bytes)]
        heads_columns = parent_of(row).get("S") == "/THead" or (len(cells) > 1 and set(cells) == {"/TH"})
        element["A"]["Scope"] = "/Column" if heads_columns else "/Row"


def _index_element_ids(pdf, elements: dict[int, dict]) -> None:
    """A data cell names its header cells by their IDs, and PDF then requires a list of the IDs. WeasyPrint writes none."""
    named = sorted((element["ID"].string, number) for number, element in elements.items() if "ID" in element)
    if named:
        # Imported here: slow to load.
        import pydyf  # type: ignore[import-untyped]  # ships no type information

        root = pdf.objects[int(pdf.catalog["StructTreeRoot"].split()[0])]
        root["IDTree"] = pydyf.Dictionary(
            {"Names": pydyf.Array([item for key, number in named for item in (pydyf.String(key), pdf.objects[number].reference)])}
        )


def _mark_page_margins_as_decoration(pdf, elements: dict[int, dict]) -> None:
    """Page numbers are marked as content but are in no part of the tag tree. Mark them as what they are."""
    # Pairs of a page number and the elements of its marked content, in order; then other pairs for links.
    numbers = pdf.objects[int(pdf.catalog["StructTreeRoot"].split()[0])]["ParentTree"]
    pairs = pdf.objects[int(numbers.split()[0])]["Nums"]
    for page_reference, owners in zip(pdf.page_references, pairs[1::2], strict=False):
        loose = {i for i, owner in enumerate(owners) if int(owner.split()[0]) not in elements}
        if not loose:
            continue
        page = pdf.objects[int(page_reference.split()[0])]
        drawing = pdf.objects[int(page["Contents"].split()[0])].stream
        for at, item in enumerate(drawing):
            if isinstance(item, dict) and item.get("MCID") in loose:
                owners[item.pop("MCID")] = "null"
                drawing[at - 1] = "/Artifact"
                item["Type"] = "/Pagination"


def _place_figure_boxes(pdf, elements: dict[int, dict]) -> None:
    """A picture's tag says where on the page it is. WeasyPrint writes that in CSS pixels from the top left, and PDF
    wants points from the bottom left. A viewer that reflows the page takes the picture from that box."""
    for element in elements.values():
        if element.get("S") != "/Figure" or "A" not in element:
            continue
        height = pdf.objects[int(element["Pg"].split()[0])]["MediaBox"][3]
        box = element["A"]["BBox"]
        left, top, right, bottom = (value * 0.75 for value in box)
        box[:] = [left, height - bottom, right, height - top]


def _kids(element: dict, elements: dict[int, dict]) -> list[dict]:
    return [elements.get(int(k.split()[0]), {}) for k in element.get("K", ()) if isinstance(k, bytes)]


def _within_item(element: dict, elements: dict[int, dict]):
    """A list item and what is in it, stopping at each list inside it."""
    yield element
    for kid in _kids(element, elements):
        if kid.get("S") in ("/L", "/TOC"):
            yield kid
        else:
            yield from _within_item(kid, elements)


def _entry_text(item: dict, elements: dict[int, dict], pdf) -> dict | None:
    """The part of a list item that holds its link to another place in the same PDF, if it has one.

    WeasyPrint puts one more element around the link of an item that has a list under it.
    """
    for element in _within_item(item, elements):
        for link in _kids(element, elements):
            if link.get("S") != "/Link":
                continue
            for reference in _kids(link, elements):
                if reference.get("Type") == "/OBJR" and "Dest" in pdf.objects[int(reference["Obj"].split()[0])]:
                    return element
    return None


def _is_contents_list(element: dict, elements: dict[int, dict], pdf) -> bool:
    for kid in _kids(element, elements):
        if kid.get("S") in ("/L", "/TOC"):
            if _is_contents_list(kid, elements, pdf):
                return True
        elif kid.get("S") in ("/LI", "/TOCI") and (
            _entry_text(kid, elements, pdf)
            or any(inner.get("S") in ("/L", "/TOC") and _is_contents_list(inner, elements, pdf) for inner in _within_item(kid, elements))
        ):
            return True
    return False


def _retag_as_contents(element: dict, elements: dict[int, dict], pdf) -> None:
    element["S"] = "/TOC"
    for kid in _kids(element, elements):
        if kid.get("S") == "/L":
            _retag_as_contents(kid, elements, pdf)
        elif kid.get("S") == "/LI":
            kid["S"] = "/TOCI"
            text = _entry_text(kid, elements, pdf)
            for part in list(_within_item(kid, elements)):
                if part.get("S") == "/LBody":
                    part["S"] = "/NonStruct"
                elif part.get("S") == "/L":
                    _retag_as_contents(part, elements, pdf)
            if text:
                text["S"] = "/Reference"


def _tag_contents_lists(pdf, elements: dict[int, dict]) -> None:
    """A table of contents is tagged as one. WeasyPrint tags it as a plain list, and a link in a plain list
    leaves macOS Preview with no links at all: its links list is empty and "next link" does not move."""
    for element in list(elements.values()):
        if element.get("S") == "/L" and _is_contents_list(element, elements, pdf):
            _retag_as_contents(element, elements, pdf)


def _finish_tags(_document, pdf) -> None:
    elements = _structure_objects(pdf)
    _add_header_scopes(elements)
    _place_figure_boxes(pdf, elements)
    _index_element_ids(pdf, elements)
    _tag_contents_lists(pdf, elements)
    _mark_page_margins_as_decoration(pdf, elements)


def _typeset(full_html: str) -> bytes:
    # Imported here: slow to load.
    from weasyprint import HTML

    return HTML(string=full_html, url_fetcher=restricted_weasyprint_url_fetcher).write_pdf(
        pdf_variant="pdf/ua-1", finisher=_finish_tags
    )


def typeset(full_html: str) -> bytes:
    """The document as PDF/UA. Raises ``RenderFailed`` when it is too large to make."""
    full_html = normalize_pdf_text(full_html)
    if len(full_html) < LONG_HTML_CHARS and full_html.count("<") < MANY_HTML_TAGS:
        return _typeset(full_html)
    html = full_html.encode("utf-8", "replace")
    if len(html) > _MAX_HTML_BYTES:
        raise RenderFailed("The document is too large to typeset")
    if not _one_at_a_time.acquire(timeout=_WAIT_SECONDS):
        raise HTTPException(
            status_code=503, detail="Another long PDF is being created. Please try again shortly.", headers={"Retry-After": "15"}
        )
    try:
        proc = subprocess.run(  # noqa: S603 - our own module; the page goes in on stdin
            [sys.executable, "-B", "-m", "app.pdf.typesetting"],
            input=html,
            capture_output=True,
            timeout=_LONGEST_SECONDS,
            check=False,
            cwd=Path(__file__).parents[2],
            env=minimal_env(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderFailed(f"Typesetting took over {_LONGEST_SECONDS} seconds") from exc
    finally:
        _one_at_a_time.release()
    if proc.returncode != 0 or not proc.stdout.startswith(b"%PDF-"):
        why = "ran out of memory" if proc.returncode == -9 else f"failed (exit {proc.returncode})"
        logger.error("Typesetting a PDF of %d characters %s: %s", len(full_html), why, proc.stderr[-500:].decode("utf-8", "replace"))
        raise RenderFailed(f"Typesetting {why}")
    return proc.stdout


def main() -> None:
    """Read HTML on stdin and write the PDF to stdout."""
    # When memory runs out, Linux ends this process and not the web server. The site's visitors go first on the processor.
    with contextlib.suppress(OSError):
        Path("/proc/self/oom_score_adj").write_text("1000")
    os.nice(10)
    sys.stdout.buffer.write(_typeset(sys.stdin.buffer.read(_MAX_HTML_BYTES).decode("utf-8")))


if __name__ == "__main__":
    main()
