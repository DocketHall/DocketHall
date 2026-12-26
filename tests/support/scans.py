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

"""Pages that are pictures, and a stand-in for tesseract, so that OCR can be tested where tesseract is not installed."""

from __future__ import annotations

from collections.abc import Callable
import io
import subprocess
from types import SimpleNamespace

import pymupdf
from PIL import Image

from app.pdf import ocr
from app.pdf.ua import render_pdf_ua

STAMP = "RECEIVED by the sample clerk, stamp 0042"


def word(text: str, x0: float = 100, y0: float = 100, x1: float = 200, y1: float = 140, conf: float = 96.0) -> dict:
    """A word as OCR reports it, with its place in pixels."""
    return {"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "conf": conf}


def page_of(typed: str = "", covered: float = 0.0, hidden: str = "", drawn: int = 0, picture: Image.Image | None = None) -> bytes:
    """A page of 400 by 400 points with a picture in its lower right corner that covers this share of it."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    if covered:
        out = io.BytesIO()
        (picture or Image.new("L", (10, 10), 200)).save(out, format="PNG")
        high = 400 if covered > 0.5 else 200
        wide = covered * 400 * 400 / high
        page.insert_image((400 - wide, 400 - high, 400, 400), stream=out.getvalue(), keep_proportion=False)
    for n in range(drawn):
        page.draw_line((n, 300), (n, 390 - n % 2))
    for n in range(0, len(typed), 50):
        page.insert_text((20, 40 + n / 2), typed[n:n + 50], fontsize=8)
    if hidden:
        page.insert_text((20, 350), hidden, render_mode=3)
    return doc.tobytes()


def tagged(image: Image.Image, *typed: str) -> bytes:
    """A tagged file that passes every other check, with this picture filling each page behind one typed line."""
    out = io.BytesIO()
    image.save(out, format="PNG")
    first, *more = typed or (STAMP,)
    body = f"<h1>{first}</h1>" + "".join(f'<h2 style="page-break-before: always">{line}</h2>' for line in more)
    with pymupdf.open(stream=render_pdf_ua("Sample paper", body), filetype="pdf") as doc:
        for page in doc:
            before = set(page.get_contents())
            page.insert_image(page.rect, stream=out.getvalue(), overlay=False, keep_proportion=False)
            for xref in set(page.get_contents()) - before:
                if b" Do" in (data := doc.xref_stream(xref)):
                    doc.update_stream(xref, b"/Artifact BMC\n" + data + b"\nEMC\n")
        return doc.tobytes()


def joined(*files: bytes) -> bytes:
    with pymupdf.open() as doc:
        for raw in files:
            with pymupdf.open(stream=raw, filetype="pdf") as one:
                doc.insert_pdf(one)
        return doc.tobytes()


class FakeTesseract:
    """Answers in the place of tesseract. Its clock stands still, except while something takes time."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.says: Callable[[str, str], list[dict]] = lambda path, layout: []  # words for an image and a layout mode
        self.takes: dict[str, float] = {}  # seconds, by layout mode
        self.turned: Callable[[str], tuple[int, float]] = lambda path: (0, 9.0)  # degrees, and how sure
        self.exit_code = 0
        self.asked: list[tuple[str, float]] = []  # the layout mode and the time limit of each reading

    def run(self, args: list[str], **options):
        path, layout = args[1], args[args.index("--psm") + 1]
        self.asked.append((layout, options["timeout"]))
        self.now += self.takes.get(layout, 0)
        if layout == "0":
            out = "Rotate: {}\nOrientation confidence: {}\n".format(*self.turned(path))
        else:
            out = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n" + "".join(
                f"5\t1\t1\t1\t1\t1\t{w['x0']}\t{w['y0']}\t{w['x1'] - w['x0']}\t{w['y1'] - w['y0']}\t{w['conf']}\t{w['text']}\n"
                for w in self.says(path, layout)
            )
        return subprocess.CompletedProcess(args, self.exit_code, out, "")

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def use_fake_tesseract(monkeypatch) -> FakeTesseract:
    fake = FakeTesseract()
    real = subprocess.run
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    monkeypatch.setattr(ocr, "time", SimpleNamespace(monotonic=lambda: fake.now, sleep=fake.sleep))
    monkeypatch.setattr(subprocess, "run", lambda args, **more: (fake.run if args[0] == "tesseract" else real)(args, **more))
    return fake
