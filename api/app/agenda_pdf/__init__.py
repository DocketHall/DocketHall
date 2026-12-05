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

"""Generate a combined PDF agenda packet (Table of Contents + items + supporting docs)."""

from .doc_renderers import apply_pdf_accessibility_metadata
from .packet_and_minutes import (
    build_agenda_packet_pdf,
    build_minutes_pdf,
    render_legislative_document_pdf,
    render_single_document_pdf,
)

__all__ = [
    "apply_pdf_accessibility_metadata",
    "build_agenda_packet_pdf",
    "build_minutes_pdf",
    "render_legislative_document_pdf",
    "render_single_document_pdf",
]
