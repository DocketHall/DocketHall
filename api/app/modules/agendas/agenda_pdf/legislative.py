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

"""Resolutions and ordinances laid out as the League of Minnesota Cities model documents are.

The template holds every word above the signatures. A paragraph says how it is set:

    [center]**RESOLUTION NO. 7**[/center]   the number line
    [title]A Resolution ...[/title]         the title: centered bold capitals
    [title-left]An Ordinance ...[/title-left]  the long title of an amendment or a code
    **Section 1.**                          bold alone on its line: a section heading
    [indent]Section 3. ...                  first line indented half an inch

The models are at lmc.org/handbook7. They use 12pt Times New Roman on Letter paper with 1 inch margins.
"""
import re

from ....pdf.lists import has_typed_list, typed_html
from ....pdf.ua import esc, esc_lines, render_pdf_ua

_WRAPPED = re.compile(r"\[(center|title|title-left)\](.*?)(?:\[/\1\])?", re.DOTALL | re.IGNORECASE)
_HEADING = re.compile(r"\*\*([^*\n]+)\*\*")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
# A blank of the model that nobody has filled in yet, printed bold and red as the model prints it.
_BLANK = re.compile(r"\[insert\b[^\]]*\]", re.IGNORECASE)

# Liberation Serif has the measurements of Times New Roman.
_CSS = """
    @page { @bottom-right { content: "Page " counter(page); font: 7.5pt "Liberation Sans", Arial, sans-serif; color: #000; } }
    body { font-family: "Liberation Serif", "Times New Roman", serif; font-size: 12pt; line-height: 1.15; color: #000; }
    p { margin: 0 0 12pt; }
    h1 { font-size: 12pt; line-height: 1.15; text-transform: uppercase; text-align: center; color: #000; margin: 0 0 12pt; }
    h2 { font-size: 12pt; line-height: 1.15; color: #000; border: 0; padding: 0; margin: 12pt 0 3pt; break-after: avoid; }
    .number { text-align: center; margin: 0 0 3pt; }
    .indent { text-indent: 0.5in; }
    .passed { margin: 0 0 30pt; }
    .blank { color: #c00000; font-weight: bold; }
    .signatures { break-inside: avoid; }
    .line { display: flex; align-items: flex-end; gap: 1pt; width: 4.75in; margin: 0 0 12pt; }
    .line p { margin: 0; overflow-wrap: anywhere; min-width: 0; max-width: 3in; }
    .line div { flex: 1; border-bottom: 0.75pt solid #000; height: 18pt; }
"""


def _marked(escaped: str) -> str:
    return _BLANK.sub(lambda m: f'<span class="blank">{m.group()}</span>', _BOLD.sub(r"<strong>\1</strong>", escaped))


def _paragraph(text: str) -> str:
    wrapped = _WRAPPED.fullmatch(text)
    if wrapped:
        kind, inner = wrapped.group(1).lower(), wrapped.group(2).strip()
        if kind == "center":
            return f'<p class="number">{_marked(esc_lines(inner))}</p>'
        align = ' style="text-align:left"' if kind == "title-left" else ""
        return f"<h1{align}>{_marked(esc_lines(inner.replace('**', '')))}</h1>"
    heading = _HEADING.fullmatch(text)
    if heading:
        return f"<h2>{_marked(esc(heading.group(1)))}</h2>"
    css = ""
    if text.lower().startswith("[indent]"):
        css, text = ' class="indent"', text[8:].strip()
    elif text.startswith("Passed by "):
        css = ' class="passed"'
    if has_typed_list(text):
        return _marked(typed_html(text))
    return f"<p{css}>{_marked(esc_lines(text))}</p>"


def _signature(name: str) -> str:
    return f'<div class="line"><p>{esc(name)}:</p><div data-tag="Form" title="Signature of {esc(name)}"></div></div>'


def render_model_body_html(*, number_line: str, title: str, body: str, signatory_primary: str,
                           signatory_secondary: str, attested: str) -> str:
    """HTML for a resolution or ordinance body with signature lines (reused by standalone PDF and inline packet)."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    parts = [_paragraph(p) for p in paragraphs]
    if not any(part.startswith("<h1") for part in parts):
        # A template of the city's own with no title line still needs a number and a main heading.
        headed = [f"<h1>{esc(title)}</h1>"]
        if not (parts and parts[0].startswith('<p class="number">')):
            headed.insert(0, f'<p class="number"><strong>{esc(number_line)}</strong></p>')
            parts = headed + parts
        else:
            parts[1:1] = headed
    parts.append(
        '<div class="signatures">' + _signature(signatory_primary) + f"<p>{esc(attested)}</p>" + _signature(signatory_secondary) + "</div>"
    )
    return "\n".join(parts)


def render_model_pdf(*, number_line: str, title: str, body: str, signatory_primary: str, signatory_secondary: str,
                     attested: str, document_title: str) -> bytes:
    """A resolution or ordinance as a Tagged PDF, with the model's signature lines under the text."""
    html = render_model_body_html(
        number_line=number_line,
        title=title,
        body=body,
        signatory_primary=signatory_primary,
        signatory_secondary=signatory_secondary,
        attested=attested,
    )
    return render_pdf_ua(document_title, html, margin="1in", extra_css=_CSS)
