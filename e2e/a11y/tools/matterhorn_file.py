"""One PDF as the Matterhorn checks and the AI judge see it: its tags with their words, and what is drawn outside them."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property
import io
import pathlib
import re
import sys
from typing import Any

from pypdf import PdfReader
from pypdf.generic import ContentStream, DictionaryObject, StreamObject

ROOT = pathlib.Path(__file__).resolve().parents[3]
for folder in (ROOT, ROOT / "e2e/a11y/tools", ROOT / "api"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
from tests.support.pdf_structure import _times as times  # noqa: E402
from tests.support.pdf_structure import elements  # noqa: E402

IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
PAINT = {b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*", b"S", b"s"}
SHOW = {b"Tj", b"TJ", b"'", b'"'}


@dataclass
class Drawn:
    """One thing drawn on a page: a run of text, an image, or a path with its box in points from the bottom left."""

    kind: str
    page: int
    marks: list[tuple[str, dict[str, Any]]]
    box: tuple[float, float, float, float]
    words: str = ""
    hidden: bool = False
    stretch: float = 100.0

    @property
    def mcid(self) -> int | None:
        return next((int(said["/MCID"]) for _, said in reversed(self.marks) if "/MCID" in said), None)

    @property
    def artifact(self) -> dict[str, Any] | None:
        return next((said for tag, said in reversed(self.marks) if tag == "/Artifact"), None)


@dataclass
class Tag:
    role: str
    element: DictionaryObject
    above: tuple[str, ...]
    marks: list[tuple[int, int]]
    parent: Tag | None = None
    kids: list[Tag] = field(default_factory=list)

    def under(self) -> Iterator[Tag]:
        yield self
        for kid in self.kids:
            yield from kid.under()

    def attributes(self) -> dict[str, Any]:
        found = self.element.get("/A")
        found = [] if found is None else found.get_object()
        said: dict[str, Any] = {}
        for one in found if isinstance(found, list) else [found]:
            said.update({name: value for name, value in one.get_object().items() if name != "/O"})
        return said


def _unicode_map(font: DictionaryObject) -> dict[int, str]:
    if "/ToUnicode" not in font:
        return {}
    text = font["/ToUnicode"].get_object().get_data().decode("latin1")
    found = {}
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.DOTALL):
        for code, said in re.findall(r"<(\w+)>\s*<(\w*)>", block):
            found[int(code, 16)] = bytes.fromhex(said).decode("utf-16-be", "replace")
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.DOTALL):
        for first, last, said in re.findall(r"<(\w+)>\s*<(\w+)>\s*<(\w+)>", block):
            for step in range(int(last, 16) - int(first, 16) + 1):
                found[int(first, 16) + step] = chr(int(said, 16) + step)
    return found


def _raw(value: Any) -> bytes:
    return bytes(value) if isinstance(value, bytes) else value.original_bytes


class File:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.reader = PdfReader(io.BytesIO(data))
        self.root = self.reader.trailer["/Root"]

    @cached_property
    def objects(self) -> list[DictionaryObject]:
        """Every dictionary in the file, those inside other objects too."""
        found: list[DictionaryObject] = []
        seen: set[int] = set()
        waiting: list[Any] = [self.reader.trailer]
        while waiting:
            raw = waiting.pop()
            if hasattr(raw, "idnum"):
                if raw.idnum in seen:
                    continue
                seen.add(raw.idnum)
            value = raw.get_object() if hasattr(raw, "get_object") else raw
            if isinstance(value, DictionaryObject):
                found.append(value)
                waiting += [value.raw_get(name) for name in value]
            elif isinstance(value, dict):  # the trailer
                waiting += [value.raw_get(name) if hasattr(value, "raw_get") else value[name] for name in value]
            elif isinstance(value, list):
                waiting += list(value)
        return found

    def with_key(self, *names: str) -> list[DictionaryObject]:
        return [one for one in self.objects if any(name in one for name in names)]

    @cached_property
    def fonts(self) -> list[DictionaryObject]:
        return [one for one in self.objects if one.get("/Type") == "/Font"]

    @cached_property
    def annotations(self) -> list[tuple[int, DictionaryObject]]:
        return [(number, note.get_object()) for number, page in enumerate(self.reader.pages) for note in page.get("/Annots") or []]

    # ----- what is drawn -----

    @cached_property
    def drawn(self) -> list[Drawn]:
        found: list[Drawn] = []
        for number, page in enumerate(self.reader.pages):
            if page.get_contents() is not None:
                found += self._walk(ContentStream(page.get_contents(), self.reader), page["/Resources"], number, IDENTITY, [])
        return found

    def _walk(self, stream: ContentStream, resources: Any, page: int, ctm: tuple, marks: list) -> Iterator[Drawn]:  # noqa: C901, PLR0912, PLR0915
        saved: list[Any] = []
        marks = list(marks)
        text = line = IDENTITY
        size, leading, mode, stretch, names = 1.0, 0.0, 0, 100.0, {}
        points: list[tuple[float, float]] = []

        def at(x: float, y: float, matrix: tuple) -> tuple[float, float]:
            return matrix[0] * x + matrix[2] * y + matrix[4], matrix[1] * x + matrix[3] * y + matrix[5]

        def box(corners: list[tuple[float, float]]) -> tuple[float, float, float, float]:
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            return min(xs), min(ys), max(xs), max(ys)

        for operands, operator in stream.operations:
            if operator == b"q":
                saved.append((ctm, names, size, mode, stretch))
            elif operator == b"Q":
                ctm, names, size, mode, stretch = saved.pop()
            elif operator == b"cm":
                ctm = times([float(v) for v in operands], ctm)
            elif operator in (b"BDC", b"BMC"):
                said = operands[1] if operator == b"BDC" else {}
                if not isinstance(said, dict):
                    said = resources["/Properties"][said].get_object()
                marks.append((str(operands[0]), said))
            elif operator == b"EMC":
                marks.pop()
            elif operator == b"BT":
                text = line = IDENTITY
            elif operator == b"Tm":
                text = line = tuple(float(v) for v in operands)
            elif operator == b"TL":
                leading = float(operands[0])
            elif operator in (b"Td", b"TD", b"T*"):
                x, y = [float(v) for v in operands] or (0.0, -leading)
                leading = -y if operator == b"TD" else leading
                text = line = times((1, 0, 0, 1, x, y), line)
            elif operator == b"Tf":
                font = resources["/Font"][operands[0]].get_object()
                names, size = _unicode_map(font), float(operands[1])
            elif operator == b"Tr":
                mode = int(operands[0])
            elif operator == b"Tz":
                stretch = float(operands[0])
            elif operator in SHOW:
                parts = operands[0] if operator == b"TJ" else [operands[-1]]
                raw = b"".join(_raw(part) for part in parts if isinstance(part, (bytes, str)))
                codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)]
                words = "".join(names.get(code, "\ufffd") for code in codes)
                place = times(text, ctm)
                left, base = place[4], place[5]
                high = abs(size * (place[0] ** 2 + place[1] ** 2) ** 0.5)
                yield Drawn("text", page, list(marks), (left, base, left + high * 0.5 * len(words), base + high), words, mode == 3, stretch)
            elif operator == b"re":
                x, y, w, h = (float(v) for v in operands)
                points += [at(x, y, ctm), at(x + w, y + h, ctm), at(x, y + h, ctm), at(x + w, y, ctm)]
            elif operator in (b"m", b"l", b"c", b"v", b"y"):
                values = [float(v) for v in operands]
                points += [at(x, y, ctm) for x, y in zip(values[::2], values[1::2], strict=True)]
            elif operator in PAINT:
                if points:
                    yield Drawn("path", page, list(marks), box(points))
                points = []
            elif operator == b"n":
                points = []
            elif operator == b"INLINE IMAGE":
                yield Drawn("image", page, list(marks), box([at(x, y, ctm) for x, y in ((0, 0), (1, 1), (0, 1), (1, 0))]))
            elif operator == b"Do":
                thing = resources["/XObject"][operands[0]].get_object()
                if thing.get("/Subtype") == "/Form":
                    inner = times([float(v) for v in thing.get("/Matrix", IDENTITY)], ctm)
                    yield from self._walk(ContentStream(thing, self.reader), thing.get("/Resources", resources), page, inner, marks)
                else:
                    yield Drawn("image", page, list(marks), box([at(x, y, ctm) for x, y in ((0, 0), (1, 1), (0, 1), (1, 0))]))

    # ----- the tags -----

    @cached_property
    def words(self) -> dict[tuple[int, int], str]:
        found: dict[tuple[int, int], str] = {}
        for one in self.drawn:
            if one.kind == "text" and one.mcid is not None and one.artifact is None:
                found[(one.page, one.mcid)] = found.get((one.page, one.mcid), "") + one.words
        return found

    @cached_property
    def tags(self) -> list[Tag]:
        """In reading order. The first is the root."""
        made: list[Tag] = []
        path: list[Tag] = []
        for element, above, marks in elements(self.reader):
            tag = Tag(str(element.get("/S") or "/Root").lstrip("/"), element, tuple(role.lstrip("/") for role in above), marks)
            del path[len(above):]
            if path:
                tag.parent = path[-1]
                path[-1].kids.append(tag)
            path.append(tag)
            made.append(tag)
        return made

    def role(self, *roles: str) -> list[Tag]:
        return [tag for tag in self.tags if tag.role in roles]

    def said(self, tag: Tag) -> str:
        """The words in a tag and in all that it holds."""
        return " ".join("".join(self.words.get(mark, "") for mark in one.marks) for one in tag.under() if one.marks).strip()

    @cached_property
    def owner(self) -> dict[tuple[int, int], Tag]:
        return {mark: tag for tag in self.tags for mark in tag.marks}

    def artifacts(self) -> list[Drawn]:
        return [one for one in self.drawn if one.artifact is not None or one.mcid is None]


def is_picture(value: Any) -> bool:
    return isinstance(value, StreamObject) and value.get("/Subtype") == "/Image"
