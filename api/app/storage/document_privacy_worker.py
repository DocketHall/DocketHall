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

"""Rewrites one PDF, Word or Excel file without the details of who made it. Run by ``document_privacy``.

This file must not import the application: it is started for every file, and it reads untrusted files
without access to the server's settings or database.
"""
from __future__ import annotations

import contextlib
import html
import io
import re
import shutil
import sys
from typing import Any
import zipfile

from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.filters import decode_stream_data
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DecodedStreamObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    StreamObject,
)

_MAX_INPUT_BYTES = 100 * 1024 * 1024
_MAX_UNPACKED_BYTES = 400 * 1024 * 1024
_MAX_PART_BYTES = 80 * 1024 * 1024  # a part that is changed is held in memory
_MAX_PARTS = 10_000
_PASSWORD_NEEDED = 3

# ------------------------------------------------------------------ photos inside a document

_ORIENTATION = 0x0112
_NEXT_JPEG_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


def _only_orientation(exif_segment: bytes) -> bytes:
    """A segment that says which way up the photo is and nothing else, or nothing."""
    exif = Image.Exif()
    try:
        exif.load(exif_segment[4:])
        turned = exif.get(_ORIENTATION)
    except Exception:
        return b""  # Unreadable details are left out like the rest.
    if turned not in range(2, 9):
        return b""
    kept = Image.Exif()
    kept[_ORIENTATION] = turned
    body = kept.tobytes()
    return b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body


def _kept_segment(marker: int, segment: bytes) -> bytes:
    if marker == 0xE1:
        return _only_orientation(segment) if segment[4:10] == b"Exif\x00\x00" else b""
    if marker == 0xE2:
        return segment if segment[4:16] == b"ICC_PROFILE\x00" else b""
    is_detail = marker == 0xFE or 0xE3 <= marker <= 0xEF
    return b"" if is_detail and marker != 0xEE else segment  # 0xEE says how the colors are stored


def clean_jpeg(data: bytes) -> bytes:
    """The same picture, not compressed again, without its details or anything after its end."""
    if not data.startswith(b"\xff\xd8"):
        return data
    out, at = [b"\xff\xd8"], 2
    while (found := _NEXT_JPEG_MARKER.search(data, at)) is not None:
        out.append(data[at:found.start()])  # the picture itself, which follows a "start of scan" segment
        at, marker = found.start(), data[found.start() + 1]
        if marker == 0xD9:
            out.append(b"\xff\xd9")
            return b"".join(out)
        end = at + 2 + int.from_bytes(data[at + 2:at + 4], "big")
        out.append(_kept_segment(marker, data[at:end]))
        at = end
    return b"".join([*out, data[at:]])


_PNG_START = b"\x89PNG\r\n\x1a\n"
_PNG_DETAILS = frozenset({b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"})


def clean_png(data: bytes) -> bytes:
    """The same picture without its comments, camera details and time, or anything after its end."""
    out, at = [_PNG_START], len(_PNG_START)
    while at + 12 <= len(data):
        size, kind = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
        end = at + 12 + size  # the length, the name and the checksum are 4 bytes each
        if kind not in _PNG_DETAILS:
            out.append(data[at:end])
        if kind == b"IEND":
            break
        at = end
    return b"".join(out)


def clean_photo(data: bytes) -> bytes:
    """A picture inside a document, told by its first bytes: its name may say another kind."""
    return clean_png(data) if data.startswith(_PNG_START) else clean_jpeg(data)


# ------------------------------------------------------------------ PDF

_COMMENTS = frozenset({
    "/Text", "/FreeText", "/Line", "/Square", "/Circle", "/Polygon", "/PolyLine", "/Highlight", "/Underline",
    "/Squiggly", "/StrikeOut", "/Stamp", "/Caret", "/Ink", "/Popup", "/FileAttachment", "/Redact",
})


def _clean_pdf_object(obj: DictionaryObject) -> None:
    for key in ("/Metadata", "/PieceInfo"):
        if key in obj:
            del obj[key]
    if obj.get("/Subtype") in _COMMENTS and "/T" in obj:
        del obj["/T"]  # who wrote the comment
    if isinstance(obj, StreamObject):
        _clean_pdf_photo(obj)


def _clean_pdf_photo(stream: StreamObject) -> None:
    """Clean a JPEG in a PDF, also one that was packed again, as with /FlateDecode around it."""
    filters = _as_list(stream.get("/Filter"))
    if not filters or filters[-1] != "/DCTDecode":
        return
    data = stream._data
    if len(filters) > 1:
        settings = _as_list(stream.get("/DecodeParms"))
        around = StreamObject()
        around._data = data
        around[NameObject("/Filter")] = ArrayObject(filters[:-1])
        if settings:
            around[NameObject("/DecodeParms")] = ArrayObject(settings[:len(filters) - 1])
        data = decode_stream_data(around)
        stream[NameObject("/Filter")] = NameObject("/DCTDecode")
        stream.pop("/DecodeParms", None)
        if len(settings) == len(filters) and isinstance(settings[-1], DictionaryObject):
            stream[NameObject("/DecodeParms")] = settings[-1]
    stream._data = clean_jpeg(data)


def _as_list(value: Any) -> list[Any]:
    """What a PDF gives as one value or as a list of them."""
    value = value.get_object() if value is not None else None
    if value is None:
        return []
    return [one.get_object() for one in value] if isinstance(value, ArrayObject) else [value]


_PDF_UA_PART = re.compile(rb"""pdfuaid:part(?:>|\s*=\s*["'])\s*(\d)""")
_NOT_IN_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _declared_pdf_ua(reader: PdfReader) -> str:
    """The PDF/UA part the file says it follows, or ''. It is about the file, not about a person."""
    with contextlib.suppress(Exception):
        described: Any = reader.root_object["/Metadata"].get_object()
        found = _PDF_UA_PART.search(described.get_data())
        if found:
            return found[1].decode()
    return ""


def _set_title(writer: PdfWriter, title: str, pdf_ua: str) -> None:
    """A screen reader announces the title, so the file gets one that says no more than its name does."""
    writer.add_metadata({"/Title": title})
    ua = f"<pdfuaid:part>{pdf_ua}</pdfuaid:part>" if pdf_ua else ""
    xmp = DecodedStreamObject()
    xmp.set_data((
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:pdfuaid="http://www.aiim.org/pdfua/ns/id/">'
        f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{html.escape(title)}</rdf:li></rdf:Alt></dc:title>{ua}'
        '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
    ).encode())
    xmp.update({NameObject("/Type"): NameObject("/Metadata"), NameObject("/Subtype"): NameObject("/XML")})
    writer.root_object[NameObject("/Metadata")] = writer._add_object(xmp)
    shown = writer.root_object.get("/ViewerPreferences")
    shown = shown.get_object() if shown is not None else DictionaryObject()
    shown[NameObject("/DisplayDocTitle")] = BooleanObject(True)
    writer.root_object[NameObject("/ViewerPreferences")] = shown


def clean_pdf(raw: bytes, title: str) -> bytes:
    """The PDF without its details. ``title`` replaces its own, which may name a person."""
    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted and not reader.decrypt(""):
        sys.exit(_PASSWORD_NEEDED)
    pages = len(reader.pages)
    pdf_ua = _declared_pdf_ua(reader)
    # Cloning keeps the whole document, with its tags and form fields, and drops its earlier versions.
    writer = PdfWriter(clone_from=reader)
    info = writer._info.get_object() if writer._info is not None else None
    writer.metadata = None
    # A description that does not say it is one is found by what points to it, before the pointers are removed.
    described = {
        ref.idnum - 1
        for obj in writer._objects
        if isinstance(obj, DictionaryObject) and "/Metadata" in obj
        and isinstance(ref := obj.raw_get("/Metadata"), IndirectObject)
    }
    for n, obj in enumerate(writer._objects):
        if not isinstance(obj, DictionaryObject):
            continue
        if obj is info or n in described or obj.get("/Type") == "/Metadata":
            writer._objects[n] = None  # nothing refers to it any more
        else:
            _clean_pdf_object(obj)
    _set_title(writer, _NOT_IN_XML.sub("", title).strip() or "Attached document", pdf_ua)
    out = io.BytesIO()
    writer.write(out)
    if not pages or len(PdfReader(io.BytesIO(out.getvalue())).pages) != pages:
        raise ValueError("Pages were lost")
    return out.getvalue()


# ------------------------------------------------------------------ Word and Excel

_EMPTY_CORE = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp='
    b'"http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>'
)
_EMPTY_APP = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns='
    b'"http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"/>'
)
_EMPTY_CUSTOM = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns='
    b'"http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"/>'
)
# Parts are matched as text: reading and writing them as XML would rename the prefixes Office relies on.
_PEOPLE = re.compile(rb"""(\s\w+:(?:author|initials|userId)\s*=\s*)(?:"[^"]*"|'[^']*')""")
_TEMPLATE = re.compile(rb"""<Relationship\b[^>]*/attachedTemplate["'][^>]*>""")
_TARGET = re.compile(rb"""(\sTarget\s*=\s*)(?:"[^"]*"|'[^']*')""")
_EXCEL_AUTHOR = re.compile(rb"(<(?:\w+:)?author>)[^<]*(</)")
_EXCEL_PERSON = re.compile(rb"""(\s(?:displayName|userId)\s*=\s*)(?:"[^"]*"|'[^']*')""")
_EXCEL_FOLDER = re.compile(rb"<x15ac:absPath\b[^>]*/>")


# What Word keeps for the cover page beside the name: the company's name is in docProps/app.xml.
_COVER_PAGE = re.compile(rb"(<(?:\w+:)?Company(?:Address|Phone|Fax|Email)>)[^<]*(</)")


def _without_template_folder(part: bytes) -> bytes:
    return _TEMPLATE.sub(lambda found: _TARGET.sub(rb'\1"Normal.dotm"', found.group()), part)


# The first pattern that matches a part's name decides what is done to it.
_PARTS = (
    (r"docprops/core\d*\.xml|.*\.psmdcp", lambda _: _EMPTY_CORE),
    (r"docprops/app\d*\.xml", lambda _: _EMPTY_APP),
    (r"docprops/custom\d*\.xml", lambda _: _EMPTY_CUSTOM),
    (r"word/_rels/settings\d*\.xml\.rels", _without_template_folder),
    (r"word/[^/]*\.xml", lambda part: _PEOPLE.sub(rb'\1"Author"', part)),
    (r"xl/(?:.*/)?comments?\d*\.xml", lambda part: _EXCEL_AUTHOR.sub(rb"\1Author\2", part)),
    (r"xl/persons/.*\.xml", lambda part: _EXCEL_PERSON.sub(rb'\1"Author"', part)),
    (r"xl/workbook\.xml", lambda part: _EXCEL_FOLDER.sub(b"", part)),
    (r"customxml/item\d*\.xml", lambda part: _COVER_PAGE.sub(rb"\1\2", part)),
    (r".*\.(?:jpe?g|jfif|png)|(?:word|xl)/media/.*", clean_photo),
)


def _change_for(name: str):
    return next((change for pattern, change in _PARTS if re.fullmatch(pattern, name.lower())), None)


def clean_office(raw: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        parts = old.infolist()
        if "[Content_Types].xml" not in old.namelist():
            raise ValueError("Not a Word or Excel file")
        if len(parts) > _MAX_PARTS or sum(p.file_size for p in parts) > _MAX_UNPACKED_BYTES:
            raise ValueError("Too large when unpacked")
        for part in parts:
            change = _change_for(part.filename)
            if change is None:
                with old.open(part) as source, new.open(part.filename, "w") as target:
                    shutil.copyfileobj(source, target)
            elif part.file_size > _MAX_PART_BYTES:
                raise ValueError("A part is too large")
            else:
                new.writestr(part.filename, change(old.read(part)))
    return out.getvalue()


def _limit_resources(cpu_seconds: int, memory_bytes: int) -> None:
    # Imported here: only Unix has it.
    import resource

    for kind, value in ((resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_AS, memory_bytes)):
        # Not every platform enforces both; the caller's time limit always applies.
        with contextlib.suppress(OSError, ValueError):
            resource.setrlimit(kind, (value, value))


def main() -> int:
    """Read a file on stdin and write the new one to stdout. Arguments: CPU seconds, memory bytes, "pdf" or "office"."""
    _limit_resources(int(sys.argv[1]), int(sys.argv[2]))
    raw = sys.stdin.buffer.read(_MAX_INPUT_BYTES)
    sys.stdout.buffer.write(clean_pdf(raw, sys.argv[4]) if sys.argv[3] == "pdf" else clean_office(raw))
    return 0


if __name__ == "__main__":
    sys.exit(main())
