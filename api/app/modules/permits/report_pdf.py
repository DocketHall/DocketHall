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

"""The landscape table that the permit report PDFs share."""
from ...pdf.ua import data_table_html, esc, render_pdf_ua


# A PDF that takes over four minutes to make is not made at all. This many long rows takes a minute or two.
_MAX_PDF_REPORT_ROWS = 2000

# What a blank means, by its column. A screen reader says only "empty cell".
_WHEN_BLANK = {
    **dict.fromkeys(("Name", "License #", "Project Address", "File Date", "Permit Type", "Owner Name", "Owner Address",
                     "Address", "Applicant / Contractor"), "Not recorded"),
    **dict.fromkeys(("Current Use Proposed Changes", "Scope"), "Not given"),
    **dict.fromkeys(("Issued", "Permit Date"), "Not issued"),
    **dict.fromkeys(("Pending Inspections", "Staff Note"), "None"),
    "Assessment Final Date": "No date recorded",
    "Closed Date": "Not closed",
    "Finaled": "Not finaled",
}


def render_landscape_table_pdf(
    title: str, subtitle: str, headers: list[str], data_rows: list[list[str]], *, totals: list[str] | None = None
) -> bytes:
    note = ""
    if len(data_rows) > _MAX_PDF_REPORT_ROWS:
        note = (
            f"<p><strong>Only the first {_MAX_PDF_REPORT_ROWS:,} of {len(data_rows):,} permits are listed here. "
            "Download the CSV file to see all of them. The totals count all of them.</strong></p>"
        )
    blanks = [_WHEN_BLANK.get(header, "") for header in headers]
    rows = [[cell or blanks[at] for at, cell in enumerate(row)] for row in data_rows[:_MAX_PDF_REPORT_ROWS]]
    if rows and totals:
        rows.append(totals)
    body = (
        f"<h1>{esc(title)}</h1>"
        f'<p class="subtitle">{esc(subtitle)}</p>'
        f"{note}"
        f"{data_table_html(headers, rows) if rows else '<p>No matching permits.</p>'}"
    )
    css = ".data-table th, .data-table td { padding: 3pt; font-size: 8pt; }"
    return render_pdf_ua(title, body, landscape=True, margin="0.4in", extra_css=css)
