"""Copies of one good sample, each with one fault. A check that passes a faulty copy proves nothing.

The faults follow e2e/a11y/faults.js, which does the same for the web pages.
usage (inside the container): planted.py <sample.pdf> <outdir>
"""
from __future__ import annotations

import pathlib
import shutil
import sys

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject, TextStringObject)

# A planted file that one viewer cannot show is proven in the others only. Each viewer still has a planted
# file for each criterion. Chromium and Firefox run different scripts, so each gets its own keyboard trap. Firefox
# never gives the focus to a link with no size.
PROVEN_IN = {"planted-trap": ("chromium",), "planted-held": ("firefox",), "planted-unsized": ("chromium",),
             "planted-back": ("chromium",), "planted-back-firefox": ("firefox",)}
# The criteria each planted file must fail
PLANTED = {
    "planted-untabbed": ("2.1.1",),   # a link in the tags that Tab never reaches
    "planted-dead": ("2.1.1",),       # a link that Enter does not open
    "planted-cropped": ("2.1.1",),    # part of each page that no key can scroll to
    "planted-trap": ("2.1.2",),       # a second field that hands the focus back to the first
    "planted-held": ("2.1.2",),       # a field that takes the focus back each time it loses it
    "planted-order": ("2.4.3",),      # Tab goes back and forth on the page
    "planted-back": ("2.4.3",),       # Tab is right, and Shift+Tab goes wrong
    "planted-back-firefox": ("2.4.3",),  # the same, as Firefox orders fields
    "planted-unsized": ("2.4.7",),    # a link with no size, so its focus mark cannot be seen
    "planted-offpage": ("2.4.11", "2.4.7"),   # a focused link outside the page
}
# Files made the same way as a planted one, without its fault. A viewer's answers count only if these pass
CONTROLS = {"control-back": ("2.4.3",)}


def _links(writer: PdfWriter) -> ArrayObject:
    return writer.pages[0]["/Annots"]


def _write(writer: PdfWriter, out: pathlib.Path, name: str) -> None:
    writer.write(out / f"{name}.pdf")


def _copy(path: pathlib.Path) -> PdfWriter:
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(path))
    return writer


def _fields(sample: pathlib.Path, out: pathlib.Path, name: str, script: str, end_page: int) -> None:
    """A copy with a field "turn" on page 1, which runs ``script`` as it is left, and a field "end"."""
    w = _copy(sample)
    fields = ArrayObject()
    for field_name, x, page, text in (("turn", 420, 0, script), ("end", 480, end_page, "")):
        field = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"), NameObject("/T"): TextStringObject(field_name),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in (x, 300, x + 50, 320)]),
            NameObject("/F"): NumberObject(4), NameObject("/DA"): TextStringObject("/Helv 8 Tf 0 g"),
            NameObject("/P"): w.pages[page].indirect_reference,
        })
        if text:
            field[NameObject("/AA")] = DictionaryObject({NameObject("/Bl"): DictionaryObject({
                NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject(text)})})
        fields.append(w._add_object(field))
        annots = w.pages[page]["/Annots"]
        annots.insert(2, fields[-1]) if field_name == "turn" else annots.append(fields[-1])
    w._root_object[NameObject("/AcroForm")] = DictionaryObject({NameObject("/Fields"): ArrayObject(list(fields))})
    _write(w, out, name)


def make(sample: pathlib.Path, out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)

    w = _copy(sample)
    del _links(w)[2]  # the tags still hold the link, and no page shows it
    _write(w, out, "planted-untabbed")

    w = _copy(sample)
    link = _links(w)[2].get_object()
    link.pop("/A", None)
    link.pop("/Dest", None)
    _write(w, out, "planted-dead")

    w = _copy(sample)
    # Two links change places on the page. A viewer may follow the tags or its own list: either way Tab jumps
    first, second = (_links(w)[i].get_object() for i in (1, 4))
    first[NameObject("/Rect")], second[NameObject("/Rect")] = second["/Rect"], first["/Rect"]
    _write(w, out, "planted-order")

    w = _copy(sample)
    link = _links(w)[2].get_object()
    x, y = float(link["/Rect"][0]), float(link["/Rect"][1])
    link[NameObject("/Rect")] = ArrayObject([FloatObject(x), FloatObject(y), FloatObject(x), FloatObject(y)])
    _write(w, out, "planted-unsized")

    w = _copy(sample)
    link = _links(w)[2].get_object()
    x0, y0, x1, y1 = (float(v) for v in link["/Rect"])
    link[NameObject("/Rect")] = ArrayObject([FloatObject(v) for v in (x0 - 900, y0, x1 - 900, y1)])
    _write(w, out, "planted-offpage")

    w = _copy(sample)
    field = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
        NameObject("/FT"): NameObject("/Tx"), NameObject("/T"): TextStringObject("held"),
        NameObject("/Rect"): ArrayObject([FloatObject(v) for v in (300, 300, 500, 330)]),
        NameObject("/F"): NumberObject(4), NameObject("/DA"): TextStringObject("/Helv 12 Tf 0 g"),
        NameObject("/P"): w.pages[0].indirect_reference,
        NameObject("/AA"): DictionaryObject({NameObject("/Bl"): DictionaryObject({
            NameObject("/S"): NameObject("/JavaScript"),
            NameObject("/JS"): TextStringObject('this.getField("held").setFocus();')})}),
    })
    ref = w._add_object(field)
    _links(w).append(ref)
    w._root_object[NameObject("/AcroForm")] = DictionaryObject({NameObject("/Fields"): ArrayObject([ref])})
    _write(w, out, "planted-held")

    w = _copy(sample)
    refs = ArrayObject()
    for number, (name, script) in enumerate((("first", ""), ("second", 'this.getField("first").setFocus();'))):
        field = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"), NameObject("/T"): TextStringObject(name),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in (300, 300 + 50 * number, 500, 330 + 50 * number)]),
            NameObject("/F"): NumberObject(4), NameObject("/DA"): TextStringObject("/Helv 12 Tf 0 g"),
            NameObject("/P"): w.pages[0].indirect_reference,
        })
        if script:
            field[NameObject("/AA")] = DictionaryObject({NameObject("/Fo"): DictionaryObject({
                NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject(script)})})
        refs.append(w._add_object(field))
    _links(w).extend(refs)
    w._root_object[NameObject("/AcroForm")] = DictionaryObject({NameObject("/Fields"): ArrayObject(list(refs))})
    _write(w, out, "planted-trap")

    # Tab is right and Shift+Tab is wrong: a field after the last link of page 1 sends the focus elsewhere as it is
    # left the second time, which is on the way back. In Chromium it goes to another field on page 1. Firefox puts
    # fields after all links of their page, so there it goes to a field on page 2, once, and the walk back comes to
    # the last link a second time. control-back is the same file without the script, and must pass
    once = 'if (this.turned) this.getField("end").setFocus(); else this.turned = true;'
    again = 'this.left = (this.left || 0) + 1; if (this.left == 2) this.getField("end").setFocus();'
    for name, script, end_page in (("planted-back", once, 0), ("planted-back-firefox", again, -1), ("control-back", "", -1)):
        _fields(sample, out, name, script, end_page)

    shutil.copy(sample, out / "planted-cropped.pdf")  # drive.py cuts the pages of this one


if __name__ == "__main__":
    make(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
