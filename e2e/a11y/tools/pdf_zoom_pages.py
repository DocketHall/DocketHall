"""What e2e/pdf-keys/zoom.py compares a viewer with: each page drawn at each zoom, and where its words are.

usage: e2e/a11y/tools/pdf-in-docker.sh <workdir> pdf_zoom_pages.py /work/<files> /work/<out> <name:page,page...>...

It also writes copies with a planted fault each, which the check must fail:
  planted-cropped   the page is cut at 60% of its width, so its right part cannot be reached
  planted-blurred   the page is a picture made for 100% zoom, so its words blur when they grow
  planted-covered   a white box lies over some words
"""
from __future__ import annotations

import json
import pathlib
import sys

import pymupdf

ZOOMS = (200, 400)


def write_page(page: pymupdf.Page, out: pathlib.Path, name: str) -> None:
    for zoom in ZOOMS:
        scale = zoom / 100 * 96 / 72
        page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY).save(out / f"{name}-{zoom}.png")
    words = [[*(round(v, 2) for v in word[:4]), word[4]] for word in page.get_text("words") if word[4].strip()]
    (out / f"{name}.json").write_text(json.dumps(words), encoding="utf-8")


def planted(source: pymupdf.Page) -> dict[str, pymupdf.Document]:
    def copy() -> pymupdf.Document:
        made = pymupdf.open()
        made.insert_pdf(source.parent, from_page=source.number, to_page=source.number)
        return made

    cropped, covered, blurred = copy(), copy(), pymupdf.open()
    box = source.rect
    cropped[0].set_cropbox(pymupdf.Rect(0, 0, box.width * 0.6, box.height))
    covered[0].draw_rect(pymupdf.Rect(box.width * 0.3, box.height * 0.3, box.width * 0.5, box.height * 0.4), color=(1, 1, 1), fill=(1, 1, 1))
    blurred.new_page(width=box.width, height=box.height).insert_image(box, stream=source.get_pixmap(dpi=96).tobytes("png"))
    return {"planted-cropped": cropped, "planted-covered": covered, "planted-blurred": blurred}


def main() -> None:
    files, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    first = True
    for wanted in sys.argv[3:]:
        name, _, numbers = wanted.partition(":")
        with pymupdf.open(files / f"{name}.pdf") as pdf:
            (out / f"{name}.pdf").write_bytes((files / f"{name}.pdf").read_bytes())
            for number in map(int, (numbers or "1").split(",")):
                write_page(pdf[number - 1], out, f"{name}-p{number}")
                if first:
                    for fault, made in planted(pdf[number - 1]).items():
                        made.save(out / f"{fault}.pdf")
                        write_page(pdf[number - 1], out, f"{fault}-p1")  # what the page should show
                    first = False


if __name__ == "__main__":
    main()
