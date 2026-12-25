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
import hashlib
import html
from html.parser import HTMLParser
import re
import unicodedata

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


def _image_html(attrs: list[tuple[str, str | None]]) -> str:
    """An embedded picture with a description, or "" for any other."""
    given = {(k or "").lower(): (v or "").strip() for k, v in attrs}
    if not given.get("alt") or not _DATA_IMAGE_RE.match(given.get("src", "")):
        return ""
    return f'<img src="{given["src"]}" alt="{html.escape(given["alt"], quote=True)}" />'


def _is_allowed_value(name: str, value: str) -> bool:
    if name == "href":
        return value.lower().startswith(("http://", "https://", "mailto:", "#"))
    if name == "scope":
        return value.lower() in ("col", "row", "colgroup", "rowgroup")
    if name in ("colspan", "rowspan"):
        return value.isdigit()
    return True


def _clean_attributes(attrs: list[tuple[str, str | None]]) -> str:
    clean: list[str] = []
    for k, v in attrs:
        ak = (k or "").lower()
        if ak not in _ALLOWED_A11Y_ATTRS or v is None:
            continue
        val = v.strip()
        if _is_allowed_value(ak, val):
            clean.append(f' {ak}="{html.escape(val, quote=True)}"')
    return "".join(clean)


class _SemanticHtmlSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._skip_depth = 0
        self._open_stack: list[str] = []
        self._open_counts: Counter[str] = Counter()  # so a stray end tag does not search the whole stack

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = (tag or "").lower()
        if t in _DROP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth or t not in _ALLOWED_A11Y_TAGS:
            return
        if t == "img":
            if image := _image_html(attrs):
                self._out.append(image)
        elif t in _VOID_A11Y_TAGS:
            self._out.append(f"<{t}{_clean_attributes(attrs)} />")
        else:
            self._out.append(f"<{t}{_clean_attributes(attrs)}>")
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


# Tags that only group or wrap. Adding or removing one changes nothing that a resident reads.
_WRAPPER_TAGS = frozenset({"article", "section", "div", "span", "header", "footer", "main", "nav", "aside", "thead", "tbody", "tfoot"})
# The only attributes that change what a resident sees or hears
_READ_ATTRS = frozenset({"href", "alt", "src", "scope", "colspan", "rowspan", "lang"})
_INVISIBLE_RE = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")


class _ReadingContent(HTMLParser):
    """What a resident gets from a sanitized page: its words and the structure around them."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[tuple[str, str]] = []  # ("" for text, else the tag an opening belongs to; what it says)
        self._open: list[str] = []  # the elements that count

    def _space(self) -> None:
        self._parts.append(("", " "))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        kept = []
        for name, value in attrs:
            value = (value or "").strip()
            counts = name in _READ_ATTRS or (name == "aria-label" and tag == "a")
            if counts and value and not (name in ("colspan", "rowspan") and value == "1"):
                kept.append(f' {name}="{html.escape(value)}"')
        if tag == "span" and not kept:
            return  # it can sit inside a word
        if tag in ("br", "hr") or (tag in _WRAPPER_TAGS and not kept):
            self._space()
            return
        if tag != "img":
            self._open.append(tag)
        self._parts.append(("" if tag == "img" else tag, f"<{tag}{''.join(sorted(kept))}>"))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if not self._open or self._open[-1] != tag:
            if tag != "span":
                self._space()
            return
        self._open.pop()
        spaced = False
        while self._parts and not self._parts[-1][0] and self._parts[-1][1].isspace():
            self._parts.pop()
            spaced = True
        # An element with nothing in it is not read. A table cell is, because it holds its column.
        empty = bool(self._parts) and self._parts[-1][0] == tag and tag not in ("td", "th")
        if empty:
            self._parts.pop()
        if spaced:
            self._space()
        if not empty:
            self._parts.append(("", f"</{tag}>"))

    def handle_data(self, data: str) -> None:
        text = _INVISIBLE_RE.sub("", data)
        if text:
            self._parts.append(("", html.escape(text)))

    def result(self) -> str:
        self.close()
        # Spacing counts only as the gap between two words, and tags are never spaced
        joined = " ".join(unicodedata.normalize("NFC", "".join(part for _, part in self._parts)).split())
        return joined.replace("> ", ">").replace(" <", "<")


def reading_content(raw_html: str) -> str:
    """The page without what nobody reads: spacing, comments, styling hooks, wrappers and empty elements."""
    parser = _ReadingContent()
    parser.feed(sanitize_accessible_html(raw_html))
    return parser.result()


def conversion_fingerprint(raw_html: str) -> str:
    """Equal for two pages that read the same, so that a change nobody can notice does not count as an edit."""
    return hashlib.sha256(reading_content(raw_html).encode("utf-8")).hexdigest()
