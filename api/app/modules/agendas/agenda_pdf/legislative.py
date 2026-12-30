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

    [center]**RESOLUTION NO. 7**[/center]   the number line, which is part of the heading when the title follows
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
_NUMBER = '<p class="number">'
# A blank of the model that nobody has filled in yet, printed bold and red as the model prints it.
_BLANK = re.compile(r"\[insert\b[^\]]*\]", re.IGNORECASE)

# Liberation Serif has the measurements of Times New Roman.
_PAGE_CSS = """
    @page { @bottom-right { content: "Page " counter(page); font: 7.5pt "Liberation Sans", Arial, sans-serif; color: #000; } }
"""


def _legislative_rules(scope: str = "") -> str:
    root = scope or "body"
    p_sel = f"{scope} " if scope else ""
    title_sel = f"{scope} h1, {scope} h4" if scope else "h1"
    section_sel = f"{scope} h2, {scope} h5" if scope else "h2"
    return f"""
    {root} {{ font-family: "Liberation Serif", "Times New Roman", serif; font-size: 12pt; line-height: 1.15; color: #000; }}
    {p_sel}p {{ margin: 0 0 12pt; }}
    {title_sel} {{ font-size: 12pt; line-height: 1.15; text-transform: uppercase; text-align: center; color: #000; margin: 0 0 12pt; }}
    {section_sel} {{ font-size: 12pt; line-height: 1.15; color: #000; border: 0; padding: 0; margin: 12pt 0 3pt; break-after: avoid; }}
    {p_sel}.number {{ display: inline-block; width: 100%; text-align: center; text-transform: none; margin: 0 0 3pt; }}
    {p_sel}.indent {{ text-indent: 0.5in; }}
    {p_sel}.passed {{ margin: 0 0 30pt; }}
    {p_sel}.blank {{ color: #c00000; font-weight: bold; }}
    {p_sel}.signatures {{ break-inside: avoid; }}
    {p_sel}.line {{ display: flex; align-items: flex-end; gap: 1pt; width: 4.75in; margin: 0 0 12pt; }}
    {p_sel}.line p {{ margin: 0; overflow-wrap: anywhere; min-width: 0; max-width: 3in; }}
    {p_sel}.line div {{ flex: 1; border-bottom: 0.75pt solid #000; height: 18pt; }}
"""


INLINE_LEGISLATIVE_CSS = _legislative_rules(".legislative-doc")
_CSS = f"{_PAGE_CSS}\n{_legislative_rules()}"


def _marked(escaped: str) -> str:
    return _BLANK.sub(lambda m: f'<span class="blank">{m.group()}</span>', _BOLD.sub(r"<strong>\1</strong>", escaped))


def _paragraph(text: str, *, title_tag: str = "h1", section_tag: str = "h2") -> str:
    wrapped = _WRAPPED.fullmatch(text)
    if wrapped:
        kind, inner = wrapped.group(1).lower(), wrapped.group(2).strip()
        if kind == "center":
            return f"{_NUMBER}{_marked(esc_lines(inner))}</p>"
        align = ' style="text-align:left"' if kind == "title-left" else ""
        return f"<{title_tag}{align}>{_marked(esc_lines(inner.replace('**', '')))}</{title_tag}>"
    heading = _HEADING.fullmatch(text)
    if heading:
        return f"<{section_tag}>{_marked(esc(heading.group(1)))}</{section_tag}>"
    css = ""
    if text.lower().startswith("[indent]"):
        css, text = ' class="indent"', text[8:].strip()
    elif text.startswith("Passed by "):
        css = ' class="passed"'
    if has_typed_list(text):
        return _marked(typed_html(text))
    return f"<p{css}>{_marked(esc_lines(text))}</p>"


def _join_number_to_title(parts: list[str], title_tag: str) -> list[str]:
    """The number lines at the top look like the title below them, so a screen reader must meet one heading, not text and a heading."""
    count = 0
    while count < len(parts) and parts[count].startswith(_NUMBER):
        count += 1
    if not count or count == len(parts) or not parts[count].startswith(f"<{title_tag}"):
        return parts
    opening, title = parts[count].split(">", 1)
    # The heading is bold already.
    numbers = [re.sub(r"</?strong>", "", part[len(_NUMBER):-len("</p>")]) for part in parts[:count]]
    lines = "".join(f'<span class="number">{number}</span> ' for number in numbers)
    return [f"{opening}>{lines}{title}", *parts[count + 1:]]


def _signature(name: str) -> str:
    """A line to sign on. The word is printed because PDF viewers do not tell a screen reader about the line, though it is tagged."""
    return f'<div class="line"><p>{esc(name)} (signature):</p><div data-tag="Form" title="Signature of {esc(name)}"></div></div>'


def render_model_body_html(*, number_line: str, title: str, body: str, signatory_primary: str,
                           signatory_secondary: str, attested: str, heading_level: int = 1) -> str:
    """HTML for a resolution or ordinance body with signature lines (reused by standalone PDF and inline packet)."""
    title_tag = f"h{heading_level}"
    section_tag = f"h{heading_level + 1}"
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    parts = [_paragraph(p, title_tag=title_tag, section_tag=section_tag) for p in paragraphs]
    if not any(part.startswith(f"<{title_tag}") for part in parts):
        # A template of the city's own with no title line still needs a number and a main heading.
        headed = [f"<{title_tag}>{esc(title)}</{title_tag}>"]
        if not (parts and parts[0].startswith(_NUMBER)):
            headed.insert(0, f"{_NUMBER}<strong>{esc(number_line)}</strong></p>")
            parts = headed + parts
        else:
            parts[1:1] = headed
    parts = _join_number_to_title(parts, title_tag)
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
