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

"""Who may use the PDF tools. Each module says so for its own files (``StoredPdfKind``)."""

from fastapi import Request

from ..auth.sessions import require_permission
from ..registry import stored_pdf_kinds


def require_pdf_tools(request: Request) -> dict:
    """For requests from residents and the settings of the tools."""
    opened_by = {kind.permission for _, kind in stored_pdf_kinds() if kind.opens_pdf_tools}
    return require_permission(*opened_by, "settings.manage")(request)


def require_document_staff(request: Request) -> dict:
    """For checking a file before it is uploaded, or for one stored file. The route then checks the permission for its kind."""
    return require_permission(*{kind.permission for _, kind in stored_pdf_kinds()}, "settings.manage")(request)
