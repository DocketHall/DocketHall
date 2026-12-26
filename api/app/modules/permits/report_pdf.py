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
# Long descriptions take more: this much text is about 700 pages.
_MAX_PDF_REPORT_CHARS = 3_000_000
# The report queries read no more than this.
_MOST_PERMITS_READ = 10_000


def _rows_that_fit(data_rows: list[list[str]]) -> int:
    chars = 0
    for count, row in enumerate(data_rows[:_MAX_PDF_REPORT_ROWS]):
        chars += sum(len(str(cell)) for cell in row)
        if chars > _MAX_PDF_REPORT_CHARS:
            return count
    return min(len(data_rows), _MAX_PDF_REPORT_ROWS)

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
    title: str, subtitle: str, headers: list[str], data_rows: list[list[str]], *, totals: list[str] | None = None,
    read_limit_reached: bool = False, file_title: str = "",
) -> bytes:
    """``file_title`` is the title of the file, when the one on the page does not tell it from other reports."""
    note = ""
    found = len(data_rows)
    kept = _rows_that_fit(data_rows)
    # A report that filters what it read has fewer rows than it read, so it says itself when it reached the limit.
    all_read = found < _MOST_PERMITS_READ and not read_limit_reached
    if kept < found:
        note = (
            f"<p><strong>Only the first {kept:,} of {found:,} permits are listed here. "
            f"Download the CSV file to see {'all of them' if all_read else 'more of them'}. "
            f"The totals count {'all of them' if all_read else f'those {found:,}'}.</strong></p>"
        )
    if not all_read:
        note += (
            f"<p><strong>This report reads at most {_MOST_PERMITS_READ:,} permits, and it reached that limit, so some "
            "permits may be missing from the report, its totals and the CSV file. Choose a shorter date range.</strong></p>"
        )
    blanks = [_WHEN_BLANK.get(header, "") for header in headers]
    rows = [[cell or blanks[at] for at, cell in enumerate(row)] for row in data_rows[:kept]]
    if rows and totals:
        rows.append(totals)
    body = (
        f"<h1>{esc(title)}</h1>"
        f'<p class="subtitle">{esc(subtitle)}</p>'
        f"{note}"
        f"{data_table_html(headers, rows) if rows else '<p>No matching permits.</p>'}"
    )
    css = ".data-table th, .data-table td { padding: 3pt; font-size: 8pt; }"
    return render_pdf_ua(file_title or title, body, landscape=True, margin="0.4in", extra_css=css)
