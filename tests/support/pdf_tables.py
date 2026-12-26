"""Whether a PDF holds the rows it was made from: each once, under marked headers, on the page and not on top of others."""

from dataclasses import dataclass, field
import io

import pymupdf
from pypdf import PdfReader

from tests.support.pdf_structure import elements, mark_positions


def squeezed(text: object) -> str:
    """Without spaces: where a line breaks in a cell depends on its width."""
    return "".join(str(text).split())


@dataclass
class Table:
    pages: set[int] = field(default_factory=set)
    header: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    named: list[bool] = field(default_factory=list)  # for each row, whether its first cell is a header
    unscoped: int = 0  # header cells that do not say what they head


def marked_words(data: bytes, reader: PdfReader) -> dict[tuple[int, int], str]:
    """The letters of each piece of marked content, found by where it starts on its line."""
    starts: dict[tuple[int, int], list[tuple[float, float, int]]] = {}
    for (page, mark), (x, y) in mark_positions(reader).items():
        for near in (int(y) - 1, int(y), int(y) + 1):
            starts.setdefault((page, near), []).append((x, y, mark))
    words: dict[tuple[int, int], str] = {}
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for number, page in enumerate(pdf):
            height = page.rect.height
            for block in page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                for line in block.get("lines", ()):
                    for letter in (c for span in line["spans"] for c in span["chars"]):
                        x, y = letter["origin"][0], height - letter["origin"][1]
                        near = [s for s in starts.get((number, int(y)), ()) if abs(s[1] - y) < 1 and s[0] <= x + 0.5]
                        if near:
                            key = (number, max(near)[2])
                            words[key] = words.get(key, "") + letter["c"]
    return words


def _scoped(element) -> bool:
    found = element.get("/A")
    found = [] if found is None else found.get_object()
    return any("/Scope" in a.get_object() for a in (found if isinstance(found, list) else [found]))


def tables(data: bytes) -> list[Table]:
    """The tables in the tags. One that runs over several pages is tagged as one table for each page."""
    reader = PdfReader(io.BytesIO(data))
    words = marked_words(data, reader)
    found: list[Table] = []
    in_head = False
    for element, above, marks in elements(reader):
        role = str(element.get("/S"))
        if role == "/Table":
            found.append(Table())
        elif "/Table" not in above or not found:
            continue
        table = found[-1]
        table.pages |= {page for page, _ in marks}
        if role in ("/THead", "/TBody"):
            in_head = role == "/THead"
        elif role == "/TR" and not in_head:
            table.rows.append([])
        elif role in ("/TH", "/TD"):
            if not in_head and not table.rows[-1]:
                table.named.append(role == "/TH")
            (table.header if in_head else table.rows[-1]).append("")
            table.unscoped += role == "/TH" and not _scoped(element)
        said = "".join(words.get(mark, "") for mark in marks)
        cells = table.header if in_head else (table.rows[-1] if table.rows else [])
        if said and cells and ("/TH" in above or "/TD" in above or role in ("/TH", "/TD")):
            cells[-1] += squeezed(said)
    return found


def layout_problems(data: bytes) -> list[str]:
    """Words past the edge of the page, and words printed over each other."""
    problems = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for page in pdf:
            words = sorted(page.get_text("words", clip=pymupdf.INFINITE_RECT()), key=lambda w: (w[1], w[0]))
            for at, word in enumerate(words):
                box = pymupdf.Rect(word[:4])
                if box.x0 < -1 or box.y0 < -1 or box.x1 > page.rect.width + 1 or box.y1 > page.rect.height + 1:
                    problems.append(f"page {page.number + 1}: {word[4]!r} runs off the page")
                for other in words[at + 1:]:
                    if other[1] > box.y1:
                        break
                    shared = box & pymupdf.Rect(other[:4])
                    if not shared.is_empty and shared.width > 1 and shared.height > box.height * 0.4:
                        problems.append(f"page {page.number + 1}: {word[4]!r} and {other[4]!r} are printed over each other")
    return problems


def tagged_words(data: bytes) -> str:
    """The words in the order of the tags, as a screen reader says them, without the bullets."""
    reader = PdfReader(io.BytesIO(data))
    words = marked_words(data, reader)
    return squeezed("".join(words.get(mark, "") for _, _, marks in elements(reader) for mark in marks)).translate(dict.fromkeys(map(ord, "•◦▪")))


def list_problems(data: bytes) -> list[str]:
    """PDF allows only a label and a body in a list item."""
    return [
        f"a list item holds a {role}" for element, above, _ in elements(PdfReader(io.BytesIO(data)))
        if above and above[-1] == "/LI" and (role := str(element.get("/S"))) not in ("/Lbl", "/LBody")
    ]


def said_in(data: bytes) -> str:
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        return squeezed("".join(page.get_text() for page in pdf))


def _row_problems(sample, found: list[Table]) -> list[str]:
    """Each row that went in comes out once in each part of its table, and no row comes out that did not go in."""
    problems = []
    by_name: dict[str, list[list[str]]] = {}
    count = 0
    for row in (row for table in found for row in table.rows):
        name, goes_on, _ = row[0].partition("(continued)")
        if goes_on and name in by_name:  # the rest of a row that is taller than a page
            before = by_name[name][-1]
            before[1:] = [one + more for one, more in zip(before[1:], row[1:], strict=True)]
            continue
        by_name.setdefault(name, []).append(list(row))
        count += 1
    for row in sample.rows:
        printed = by_name.get(squeezed(row[0]), [])
        if len(printed) != sample.parts:
            problems.append(f"the row {row[0]!r} is there {len(printed)} times, not {sample.parts}")
        cells = [cell for part in printed for cell in part]
        problems += [f"the row {row[0]!r} lacks {cell!r}" for cell in row if squeezed(cell) not in cells]
    wanted = len(sample.rows) * sample.parts + sample.more_rows
    if sample.rows and count != wanted:
        problems.append(f"the tables have {count} rows, not {wanted}")
    return problems


def sample_problems(sample) -> list[str]:
    """What is wrong with one sample of tests/support/pdf_long_samples.py, compared with what it was made from."""
    found = tables(sample.pdf)
    problems = _row_problems(sample, found)
    for table in found:
        if table.unscoped:
            problems.append(f"page {min(table.pages) + 1}: {table.unscoped} header cells do not say what they head")
        if not table.rows:
            problems.append("a table has no rows")
        if len(table.pages) > 1:
            problems.append(f"one table is on pages {sorted(page + 1 for page in table.pages)}, with one set of headers")
        if table.rows and len(table.rows[0]) > 2 and (not table.header or not all(table.header)):
            problems.append(f"page {min(table.pages, default=0) + 1}: a table has no headers, or an empty one: {table.header}")
    said = said_in(sample.pdf)
    problems += [f"{words!r} is not said" for words in sample.words if squeezed(words) not in said]
    problems += [f"{words!r} is said" for words in sample.unsaid if squeezed(words) in said]
    if sample.no_table and found:
        problems.append("there is a table, but nothing to put in it")
    if sample.typed and (times := tagged_words(sample.pdf).count(squeezed(sample.typed))) != sample.times_typed:
        problems.append(f"the typed text is read in its order {times} times, not {sample.times_typed}")
    return problems + list_problems(sample.pdf) + layout_problems(sample.pdf)
