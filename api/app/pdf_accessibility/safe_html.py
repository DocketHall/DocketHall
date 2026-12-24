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

"""Which HTML a web version of a document may hold."""
from collections import Counter
import html
from html.parser import HTMLParser
import re

_ALLOWED_A11Y_TAGS = frozenset({
    "article", "section", "header", "footer", "main", "nav", "aside",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "br", "hr", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td",
    "strong", "b", "em", "i", "u", "small", "blockquote", "pre", "code",
    "figure", "figcaption", "a", "span", "div", "img",
})
_VOID_A11Y_TAGS = frozenset({"br", "hr", "img"})
# Pictures are kept inside the saved page itself, so nothing is ever fetched from elsewhere
_DATA_IMAGE_RE = re.compile(r"^data:image/(?:png|jpeg);base64,[A-Za-z0-9+/]+={0,2}$")
_DROP_CONTENT_TAGS = frozenset({"script", "style", "iframe", "object", "embed", "svg", "math"})
_ALLOWED_A11Y_ATTRS = frozenset({"scope", "colspan", "rowspan", "aria-label", "lang", "class", "href"})
TAG_STRIP_RE = re.compile(r"<[^<>]+>")


class _SemanticHtmlSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._skip_depth = 0
        self._open_stack: list[str] = []
        self._open_counts: Counter[str] = Counter()  # so a stray end tag does not search the whole stack

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: C901
        t = (tag or "").lower()
        if t in _DROP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth or t not in _ALLOWED_A11Y_TAGS:
            return
        clean_attrs: list[str] = []
        if t == "img":
            given = {(k or "").lower(): (v or "").strip() for k, v in attrs}
            if not given.get("alt") or not _DATA_IMAGE_RE.match(given.get("src", "")):
                return
            self._out.append(f'<img src="{given["src"]}" alt="{html.escape(given["alt"], quote=True)}" />')
            return
        for k, v in attrs:
            ak = (k or "").lower()
            if ak not in _ALLOWED_A11Y_ATTRS or v is None:
                continue
            val = v.strip()
            if ak == "href":
                low = val.lower()
                if not (low.startswith("http://") or low.startswith("https://") or low.startswith("mailto:") or low.startswith("#")):
                    continue
            elif ak == "scope" and val.lower() not in ("col", "row", "colgroup", "rowgroup"):  # noqa: SIM114
                continue
            elif ak in ("colspan", "rowspan") and not val.isdigit():
                continue
            clean_attrs.append(f' {ak}="{html.escape(val, quote=True)}"')
        if t in _VOID_A11Y_TAGS:
            self._out.append(f"<{t}{''.join(clean_attrs)} />")
        else:
            self._out.append(f"<{t}{''.join(clean_attrs)}>")
            self._open_stack.append(t)
            self._open_counts[t] += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if (tag or "").lower() in _DROP_CONTENT_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_endtag(self, tag: str) -> None:
        t = (tag or "").lower()
        if t in _DROP_CONTENT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth or t not in _ALLOWED_A11Y_TAGS or t in _VOID_A11Y_TAGS:
            return
        if self._open_counts[t]:
            while self._open_stack:
                top = self._open_stack.pop()
                self._open_counts[top] -= 1
                self._out.append(f"</{top}>")
                if top == t:
                    break

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data:
            self._out.append(html.escape(data))

    def get_html(self) -> str:
        while self._open_stack:
            self._out.append(f"</{self._open_stack.pop()}>")
        return "".join(self._out).strip()


def sanitize_accessible_html(raw_html: str) -> str:
    """Strip unsafe tags, attributes, and URLs from semantic companion HTML."""
    s = _SemanticHtmlSanitizer()
    s.feed(raw_html or "")
    s.close()
    return s.get_html()


def html_to_plain_text(safe_html: str) -> str:
    txt = TAG_STRIP_RE.sub(" ", safe_html or "")
    return " ".join(html.unescape(txt).split())
