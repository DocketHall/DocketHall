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

"""Layout-aware PDF parser, local OCR fallback, & multi-city legal tree splitter."""
from __future__ import annotations

from ....pdf.check_worker import (
    format_page_list,
)
from ....pdf.ocr import (
    extract_pdf_document,
    page_needs_ocr,
)
from .ocr_and_clean import (
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    infer_section_info_from_filename,
)
from .section_splitter import split_section_body_into_children
from .tree_parser import parse_code_pdf
