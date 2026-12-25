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

"""The name a PDF is saved under. macOS Preview and Safari announce a PDF by its file name, not by its title."""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from urllib.parse import quote

logger = logging.getLogger(__name__)

# A file name may hold 255 bytes, and a dash or an accented letter takes more than one.
_MOST_CHARACTERS = 80
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')


def _without_marks(text: str) -> str:
    """Without the marks that a file name or a header cannot hold."""
    return " ".join(_UNSAFE.sub(" ", text).split())


def _title_of(pdf: bytes) -> str:
    try:
        # Imported here: slow to load.
        from pypdf import PdfReader

        metadata = PdfReader(io.BytesIO(pdf)).metadata
        return str(metadata.title or "") if metadata else ""
    except Exception:
        logger.warning("Could not read a PDF's title to name its file", exc_info=True)
        return ""


def named_for(title: str, fallback: str, disposition: str = "inline", suffix: str = "") -> str:
    """A Content-Disposition naming the file after ``title``, or ``fallback`` (without ".pdf") if there is none.

    A ``suffix`` says which one of several files with that title this is. A long title is cut to leave room for it.
    """
    end = f", {_without_marks(suffix)}" if suffix else ""
    name = _without_marks(title)[:max(0, _MOST_CHARACTERS - len(end))].strip(" .")
    name = f"{name}{end}" if name else fallback
    plain = unicodedata.normalize("NFKD", name.replace("\u2014", "-").replace("\u2013", "-"))
    plain = _without_marks(plain.encode("ascii", "ignore").decode()) or fallback  # again: NFKD can make a quote
    header = f'{disposition}; filename="{plain}.pdf"'
    return header if plain == name else f"{header}; filename*=UTF-8''{quote(name, safe='')}.pdf"


def named_for_title(pdf: bytes, fallback: str, disposition: str = "inline", suffix: str = "") -> str:
    """``named_for`` the title written in the PDF itself."""
    return named_for(_title_of(pdf), fallback, disposition, suffix)
