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

"""Shared WeasyPrint PDF/UA-1 renderer for tagged, accessible platform-generated PDFs."""
from __future__ import annotations

import base64
import html
import logging
import re
import unicodedata
from collections.abc import Iterable, Sequence

logger = logging.getLogger(__name__)

# Unicode Mathematical Alphanumeric Symbols (U+1D400..U+1D7FF) and letterlike
# italic/script characters (e.g. U+210E Planck constant 'ℎ' -> 'h') are not
# present in Liberation Sans and cause veraPDF ISO 14289-1:2014 7.21.8 (.notdef)
# failures plus poor screen-reader pronunciation.
_MATH_STYLE_RE = re.compile(r"[\u2100-\u214f\U0001d400-\U0001d7ff]")


def normalize_pdf_text(text: str) -> str:
    """Normalize mathematical-styled Unicode letters/digits to plain glyphs."""
    if not text or not _MATH_STYLE_RE.search(text):
        return text

    def _repl(match: re.Match[str]) -> str:
        ch = match.group(0)
        norm = unicodedata.normalize("NFKC", ch)
        return norm if norm.isascii() and norm.isalnum() else ch

    return _MATH_STYLE_RE.sub(_repl, text)


def esc(val: object) -> str:
    """HTML-escape any value for safe embedding in PDF/UA templates."""
    return html.escape(str(val if val is not None else ""))


def restricted_weasyprint_url_fetcher(url: str, *args, **kwargs):
    """Allow only inline data:image/ URIs during WeasyPrint PDF rendering; block file:// and network fetches."""
    clean = str(url or "").strip()
    if clean.lower().startswith("data:image/"):
        # Imported here: slow to load.
        from weasyprint import URLFetcher
        return URLFetcher(allowed_protocols=("data",)).fetch(clean, *args, **kwargs)
    raise ValueError(f"Blocked external or file URL in PDF rendering: {clean[:80]}")


restricted_weasyprint_url_fetcher._fail_on_errors = False  # type: ignore[attr-defined]


_PLACEHOLDER_ALTS = {
    "", "alt", "alt text", "alternative text", "alternate text", "description", "diagram", "figure",
    "graphic", "image", "img", "photo", "photograph", "picture", "screenshot", "untitled",
}
_FILE_NAME_ALT_RE = re.compile(
    r"^(?:\S+\.(?:png|jpe?g|gif|webp|bmp|tiff?|svg|heic)|(?:img|dsc|dscn|image|photo|picture|screenshot)[-_ ]?\d+)$",
    re.IGNORECASE,
)


def is_placeholder_alt(text: str | None) -> bool:
    """True when image alt text is empty, a stock word or a file name, so it describes nothing."""
    clean = " ".join(str(text or "").split()).strip(" .[]").lower()
    return clean in _PLACEHOLDER_ALTS or bool(_FILE_NAME_ALT_RE.match(clean))


NO_DESCRIPTION_ALT = "Image without a description"


def qr_img_html(verify_url: str, alt: str, *, size_pt: int = 64) -> str:
    """A QR code as an <img> with real alt text (WeasyPrint ignores labels on inline SVG). Empty on failure."""
    try:
        # Imported here: slow to load.
        from reportlab.graphics import renderSVG
        from reportlab.graphics.barcode import qr
        from reportlab.graphics.shapes import Drawing

        widget = qr.QrCodeWidget(verify_url)
        x0, y0, x1, y1 = widget.getBounds()
        drawing = Drawing(
            size_pt, size_pt, transform=[size_pt / max(1.0, x1 - x0), 0, 0, size_pt / max(1.0, y1 - y0), 0, 0]
        )
        drawing.add(widget)
        svg = renderSVG.drawToString(drawing)
        if isinstance(svg, str):
            svg = svg.encode("utf-8")
        data = base64.b64encode(svg).decode("ascii")
    except Exception:
        logger.warning("Unable to draw verification QR code", exc_info=True)
        return ""
    return (
        f'<img src="data:image/svg+xml;base64,{data}" alt="{esc(alt)}" '
        f'style="width:{size_pt}pt;height:{size_pt}pt;flex-shrink:0;" />'
    )


def kv_table_html(rows: Iterable[tuple[str, object]], *, caption: str = "") -> str:
    """Render an accessible key/value table with scope='row' headers."""
    cap = f"<caption>{esc(caption)}</caption>" if caption else ""
    body = "".join(
        f'<tr><th scope="row">{esc(k)}</th><td>{esc(v)}</td></tr>'
        for k, v in rows
    )
    return f'<table class="kv-table">{cap}<tbody>{body}</tbody></table>'


def data_table_html(
    headers: Sequence[str],
    rows: Iterable[Sequence[object]],
    *,
    caption: str = "",
) -> str:
    """Render an accessible data table with thead and scope='col' headers."""
    cap = f"<caption>{esc(caption)}</caption>" if caption else ""
    head = "".join(f'<th scope="col">{esc(h)}</th>' for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f'<table class="data-table">{cap}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def render_pdf_ua(
    title: str,
    body_html: str,
    *,
    lang: str = "en-US",
    landscape: bool = False,
    margin: str = "0.65in",
    extra_css: str = "",
    watermark_text: str = "",
    show_page_numbers: bool = True,
) -> bytes:
    """Render semantic HTML into a tagged PDF/UA-1 document with WeasyPrint."""
    size_rule = "letter landscape" if landscape else "letter portrait"
    page_counter = (
        '@bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 8pt; color: #334155; }'
        if show_page_numbers
        else ""
    )
    wm_html = f'<div class="draft-watermark">{esc(watermark_text)}</div>' if watermark_text else ""
    full_html = f"""<!doctype html>
<html lang="{esc(lang)}">
<head>
  <meta charset="utf-8" />
  <title>{esc(title or "Municipal Document")}</title>
  <style>
    @page {{
      size: {size_rule};
      margin: {margin};
      {page_counter}
    }}
    body {{
      font-family: "Liberation Sans", "DejaVu Sans", Arial, sans-serif;
      font-size: 9.5pt;
      line-height: 1.4;
      color: #0f172a;
      margin: 0;
    }}
    h1 {{ font-size: 16pt; line-height: 1.25; margin: 0 0 6pt; color: #0f172a; }}
    h2 {{ font-size: 12pt; line-height: 1.3; margin: 12pt 0 4pt; color: #1e3a8a; border-bottom: 1px solid #cbd5e1; padding-bottom: 2pt; }}
    h3 {{ font-size: 10.5pt; line-height: 1.3; margin: 8pt 0 3pt; color: #0f172a; }}
    p {{ margin: 0 0 5pt; }}
    ul, ol {{ margin: 3pt 0 7pt 16pt; padding: 0; }}
    li {{ margin-bottom: 2pt; }}
    .meta {{ font-size: 8.5pt; color: #334155; margin-bottom: 8pt; }}
    .subtitle {{ font-size: 9.5pt; color: #1e293b; margin-bottom: 8pt; }}
    .small {{ font-size: 8pt; color: #334155; }}
    .section {{ margin-top: 10pt; }}
    .page-break {{ page-break-before: always; break-before: page; }}
    table {{ border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; }}
    caption {{ caption-side: top; text-align: left; font-weight: bold; font-size: 9pt; color: #334155; margin-bottom: 3pt; }}
    th, td {{ border: 0.5pt solid #cbd5e1; padding: 4pt 6pt; text-align: left; vertical-align: top; font-size: 8.5pt; word-wrap: break-word; }}
    thead th {{ background: #1e3a8a; color: #ffffff; font-weight: bold; }}
    .kv-table th {{ width: 28%; background: #f1f5f9; color: #0f172a; font-weight: bold; }}
    .data-table tbody tr:nth-child(even) td {{ background: #f8fafc; }}
    .total-row th, .total-row td {{ font-weight: bold; background: #e2e8f0; }}
    .box {{ border: 0.75pt solid #cbd5e1; border-radius: 3pt; padding: 7pt 9pt; margin: 6pt 0; background: #f8fafc; }}
    .draft-watermark {{
      position: fixed;
      top: 42%;
      left: 8%;
      width: 84%;
      text-align: center;
      font-size: 26pt;
      font-weight: bold;
      color: rgba(185, 28, 28, 0.2);
      transform: rotate(-32deg);
      z-index: -1;
    }}
    {extra_css}
  </style>
</head>
<body>
  {wm_html}
  {body_html}
</body>
</html>"""
    # Imported here: slow to load.
    from weasyprint import HTML

    return HTML(string=normalize_pdf_text(full_html), url_fetcher=restricted_weasyprint_url_fetcher).write_pdf(pdf_variant="pdf/ua-1")
