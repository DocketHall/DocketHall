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

"""One check of one stored file, for the screens where staff read it."""
from collections.abc import Callable
import os

from fastapi import HTTPException

from ..pdf import check as pdf_check
from ..storage import document_bucket
from . import stored_files
from .stored_audit import _OFFICE_EXTENSIONS, _OLD_OFFICE_EXTENSIONS, _check_slot


def file_problems(filename: str, load: Callable[[], bytes]) -> list[str]:
    """What is wrong with a file, in plain words. ``load`` gives its content, and is called only for a type that is checked."""
    ext = os.path.splitext(filename.lower())[1]
    if ext in _OLD_OFFICE_EXTENSIONS:
        return [f"This is an old type of file ({ext}), which cannot be checked."]
    if ext != ".pdf" and ext not in _OFFICE_EXTENSIONS:
        return []
    with _check_slot():
        raw = load()
        try:
            report = pdf_check.check_any_file(raw, filename)
        except HTTPException as exc:
            if exc.status_code not in (400, 422):
                raise
            return [str(exc.detail)]
    return pdf_check.plain_problems(report)


def stored_file_problems(object_key: str, filename: str) -> dict[str, list[str]]:
    """What is wrong with a stored file, for a warning beside it. Files of other types have nothing to check."""
    return {"problems": file_problems(filename, lambda: stored_files.read_bounded_storage_pdf(document_bucket(), object_key.lstrip("/")))}
