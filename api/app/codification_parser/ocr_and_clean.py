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

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
import io
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

from ..env import settings as env_settings

MAX_OCR_PAGES = env_settings.max_ocr_pages
MAX_OCR_SECONDS = env_settings.max_ocr_seconds
OCR_SLOT_WAIT_SECONDS = env_settings.ocr_slot_wait_seconds
_MAX_OCR_PIXEL_SIDE = 3500
_MAX_OCR_PIXEL_AREA = 12_000_000
from ..pdf.check_worker import format_page_list
from ..pdf.typesetting import normalize_pdf_text
from ..pdf.limits import _PDF_OCR_SEMAPHORE, _TENANT_OCR_LIMITER
from .. import tenancy
from ..tenancy import get_current_tenant_schema, tenant_context
logger = logging.getLogger(__name__)
_DEFAULT_OCR_DPI = 200

_PAGE_HDR_PATTERNS = [
    re.compile(r"^Code\s+\d+[A-Za-z]?\s*[-–—]\s*page\s+\d+.*$", re.IGNORECASE),
    re.compile(r"^Page\s+\d+(?:\s+of\s+\d+)?$", re.IGNORECASE),
    re.compile(r"^[-–—]?\s*\d{1,4}\s*[-–—]?$"),
    re.compile(r"^(?:City|Town|Village)\s+of\s+.{2,60}?(?:Code|Ordinances)\s*[-–—|]?\s*(?:Page\s*\d+)?$", re.IGNORECASE),
]

# One character class repeated, not two that overlap: a long run of letters is then read only once.
_CHAPTER_LINE_RE = re.compile(
    r"^(?:CHAPTER|TITLE)\s+([0-9IVXLCM][A-Za-z0-9.-]*)\b(?:\s*[-–—:.]\s*(.+))?$",
    re.IGNORECASE,
)
_ARTICLE_LINE_RE = re.compile(
    r"^(ARTICLE|DIVISION|PART)\s+([0-9IVXLCM]+)\b(?:\s*[-–—.:]\s*(.+))?$",
    re.IGNORECASE,
)
_PREFIXED_SEC_LINE_RE = re.compile(
    r"^(?:Sec(?:tion)?\.?|§+)\s*([0-9]+(?:[-.][0-9A-Za-z]+)*)\.?(?:\s*[-–—.:]\s*|\s+)(.*)$",
    re.IGNORECASE,
)
_DOTTED_3PART_LINE_RE = re.compile(r"^(\d{1,3}\.\d{1,3}\.\d{1,4}[A-Za-z]?)\.?(?:\s+(.*)|$)")
_DOTTED_SERIES_LINE_RE = re.compile(r"^(\d{1,4}[A-Za-z]?\.\d{2,4}[A-Za-z]?)\.?(?:\s+(.*)|$)")
_HYPHEN_SEC_LINE_RE = re.compile(r"^(\d{1,3}-\d{1,4}[A-Za-z]?)\.?\s+([A-Z].*)$")
_TOP_SEC_TITLE_RE = re.compile(r"^(\d{2,4}[A-Za-z]?)\.\s+([A-Z][A-Z0-9\s,&/'():-]{2,})$")
_SUBD_RE = re.compile(r"^(?:Subd(?:ivision)?\.?)\s*(\d+[A-Za-z]?)\.?(?:\s+(.*)|$)", re.IGNORECASE)
_PAREN_OUTLINE_RE = re.compile(r"^(?:\([a-z]{1,2}\)|\(\d{1,3}\)|\([A-Z]{1,2}\)|\([ivxlcdm]{1,5}\))\s+")
_DOT_OUTLINE_RE = re.compile(r"^(?:[A-Z]|\d{1,3}|[a-z])\.\s+\S")
_TABLE_ROW_RE = re.compile(r"^\|.*\|$")
_BULLET_RE = re.compile(r"^(?:[•●▪▫◦\*]\s+|-\s+\S)")
_HISTORY_RE = re.compile(
    r"""^(?:["'(]?(?:AMENDED|ADOPTED|ENACTED|REPEALED|ADDED|UPDATED)\s+BY\s+ORD|\((?:Ord\.?|Code\s+\d{4}|Prior\s+Code|Res\.?|State\s+Law))""",
    re.IGNORECASE,
)
_ORDAINING_RE = re.compile(r"^The\s+(?:City\s+)?Council\s+of\s+.+does\s+ordain", re.IGNORECASE)
_TOC_DOTS_RE = re.compile(r"(?:\.{4,}\s*\d{1,4}|\s{3,}\d{1,4})$")

_ORD_NUM_RE = re.compile(
    r"\bOrd(?:inance)?\.?\s*(?:No\.?\s*|#\s*)?([0-9]{2,4}[-–][0-9A-Za-z]+|[0-9]+)\b",
    re.IGNORECASE,
)
_DATE_MONTH_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})\b",
    re.IGNORECASE,
)
_DATE_NUM_RE = re.compile(r"(?<!\d)(\d{4}[-.]\d{2}[-.]\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})(?!\d)")

_MINOR_TITLE_WORDS = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}

_PUNCT_HEAD_RE = re.compile(r"^([A-Z][A-Za-z0-9\s,&/'()–-]{1,95}?)[.:](?:\s+(.*)|$)")
_CAPS_ONLY_HEAD_RE = re.compile(r"^([A-Z][A-Z0-9\s,&/'()–-]{2,95})$")
_CAPS_INLINE_HEAD_RE = re.compile(r"^([A-Z][A-Z0-9\s,&/'()–-]{2,80}?)\s+(?=[A-Z][a-z])(.*)$")

_SLASH_GLYPH_RE = re.compile(r"/i?\d+\b")
_CID_TOKEN_RE = re.compile(r"\(cid:\d+\)")
_ENGLISH_WORD_RE = re.compile(r"\b[A-Za-z]{3,25}\b")



def smart_title(text: str) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return ""
    if not clean.isupper():
        return clean
    words = clean.split(" ")
    out = []
    for idx, w in enumerate(words):
        lw = w.lower()
        if idx > 0 and idx < len(words) - 1 and lw in _MINOR_TITLE_WORDS:
            out.append(lw)
        else:
            out.append(w.capitalize())
    return " ".join(out)


# The patterns below may retry from each character of a run of whitespace, so runs are kept short first.
_LONG_WHITESPACE_RE = re.compile(r"(?<!\s)\s{100,}")


def _collapse_long_whitespace(text: str) -> str:
    """Shorten very long runs of whitespace. Reflowing would reduce them to one space or one blank line anyway."""

    def _shorten(match: re.Match[str]) -> str:
        line_breaks = len(f"x{match.group(0)}x".splitlines()) - 1
        return "\n" * min(line_breaks, 2) or " "

    return _LONG_WHITESPACE_RE.sub(_shorten, text)


def _normalize_raw_text(raw: str) -> str:

    txt = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    txt = txt.replace("\xa0", " ").replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\t", " ")
    txt = _collapse_long_whitespace(normalize_pdf_text(txt))
    # Collapse OCR/kerning single-letter spaces in all-caps headings like "C OMPLIANCE" -> "COMPLIANCE"
    txt = re.sub(r"\b([A-Z])\s+([A-Z]{3,})\b", r"\1\2", txt)
    return txt


def _edge_template(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.strip())).lower()


_MAX_HEADING_CHARS = 120


def _is_standalone_heading_text(text: str) -> bool:
    s = (text or "").strip()
    if not s or len(s) > _MAX_HEADING_CHARS:
        return False
    if _TOP_SEC_TITLE_RE.match(s) or _CHAPTER_LINE_RE.match(s) or _ARTICLE_LINE_RE.match(s):
        return True
    for rx in (_DOTTED_3PART_LINE_RE, _DOTTED_SERIES_LINE_RE, _PREFIXED_SEC_LINE_RE):
        m = rx.match(s)
        if m:
            rest = (m.group(2) or "").strip() if len(m.groups()) >= 2 else ""
            if rest and _CAPS_ONLY_HEAD_RE.match(rest) and not rest.endswith("."):
                return True
    return False


def _is_structural_line(line: str) -> bool:
    for rx in (
        _CHAPTER_LINE_RE,
        _ARTICLE_LINE_RE,
        _DOTTED_3PART_LINE_RE,
        _DOTTED_SERIES_LINE_RE,
        _PREFIXED_SEC_LINE_RE,
        _TOP_SEC_TITLE_RE,
    ):
        if rx.match(line):
            return True
    return False


_PREP_WRAP_RE = re.compile(r"\b(?:in|into|of|under|to|with|by|per|from|see|than|or|and)\s*$", re.IGNORECASE)


def _is_boundary_line(line: str, prev_line: str = "") -> bool:
    if not line:
        return False
    prev = (prev_line or "").rstrip()
    prev_wrap_ref = bool(prev and _PREP_WRAP_RE.search(prev))
    for rx in (
        _CHAPTER_LINE_RE,
        _ARTICLE_LINE_RE,
        _PREFIXED_SEC_LINE_RE,
        _DOTTED_3PART_LINE_RE,
        _DOTTED_SERIES_LINE_RE,
        _HYPHEN_SEC_LINE_RE,
        _TOP_SEC_TITLE_RE,
        _SUBD_RE,
        _PAREN_OUTLINE_RE,
        _BULLET_RE,
        _HISTORY_RE,
        _ORDAINING_RE,
    ):
        m = rx.match(line)
        if m:
            if rx in (_PREFIXED_SEC_LINE_RE, _DOTTED_3PART_LINE_RE, _DOTTED_SERIES_LINE_RE, _HYPHEN_SEC_LINE_RE):
                rest = (m.group(2) or "").strip() if len(m.groups()) >= 2 else ""
                if (rest and rest[0].islower()) or (rx == _PREFIXED_SEC_LINE_RE and prev_wrap_ref):
                    return False
            return True
    if (  # noqa: SIM103
        _DOT_OUTLINE_RE.match(line)
        and (not prev or prev.endswith((".", ":", ";", ")", '"', "!", "?")) or len(prev) <= 72)
    ):
        return True
    return False


def page_needs_ocr(text: str) -> tuple[bool, str]:
    """Detect empty/scanned pages or broken-CMap glyph strings needing raster OCR."""
    raw = _normalize_raw_text(text)
    stripped = re.sub(r"\s+", " ", raw).strip()
    if not stripped or len(stripped) < 25:
        return (True, "empty_text")
    if len(stripped) < 120 and any(rx.match(stripped) for rx in _PAGE_HDR_PATTERNS[:3]):
        return (True, "empty_text")

    non_ws = re.sub(r"\s+", "", raw)
    n_non_ws = len(non_ws)
    tokens = stripped.split()

    slash_hits = len(_SLASH_GLYPH_RE.findall(raw))
    if slash_hits >= 6 and (slash_hits / max(1, len(tokens))) >= 0.15:
        return (True, "garbled_fonts")

    cid_hits = len(_CID_TOKEN_RE.findall(raw))
    if cid_hits >= 4:
        return (True, "garbled_fonts")

    bad_chars = sum(
        1
        for ch in non_ws
        if ord(ch) == 0xFFFD or (0xE000 <= ord(ch) <= 0xF8FF) or (ord(ch) < 32)
    )
    if n_non_ws > 0 and (bad_chars / n_non_ws) >= 0.08:
        return (True, "garbled_fonts")

    if n_non_ws >= 60:
        alpha_chars = sum(1 for ch in non_ws if ch.isalpha())
        if (alpha_chars / n_non_ws) < 0.30:
            return (True, "garbled_fonts")
        words = [
            w for w in _ENGLISH_WORD_RE.findall(stripped)
            if re.search(r"[AEIOUYaeiouy]", w)
        ]
        if n_non_ws >= 140 and len(words) < 5:
            return (True, "garbled_fonts")

    return (False, "")


def _tesseract_available() -> bool:
    return bool(shutil.which("tesseract"))


def _compute_ocr_scale(width_pt: float, height_pt: float) -> float | None:
    if (
        not math.isfinite(width_pt)
        or not math.isfinite(height_pt)
        or width_pt <= 0
        or height_pt <= 0
    ):
        return None
    scale = _DEFAULT_OCR_DPI / 72.0
    scale = min(scale, _MAX_OCR_PIXEL_SIDE / width_pt, _MAX_OCR_PIXEL_SIDE / height_pt)
    scale = min(scale, math.sqrt(_MAX_OCR_PIXEL_AREA / (width_pt * height_pt)))
    return scale if scale > 0 else None


def _build_tesseract_env() -> dict[str, str]:
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "OMP_THREAD_LIMIT": "1",
    }
    for key in ("LANG", "LC_ALL", "TESSDATA_PREFIX"):
        val = os.environ.get(key)
        if val:
            env[key] = val
    return env


# Tesseract language packs by the primary subtag of a document's language
_TESSERACT_LANGS = {"en": "eng", "es": "spa", "fr": "fra", "de": "deu", "pt": "por", "vi": "vie", "so": "som", "hmn": "hmn"}
_LOW_CONFIDENCE_PAGE = 70.0
_NOISE_WORD_CONFIDENCE = 30.0


def tesseract_language(tag: str) -> str:
    """The installed tesseract language for a document language tag such as ``es-US``."""
    code = _TESSERACT_LANGS.get((tag or "").split("-")[0].split("_")[0].strip().lower(), "eng")
    if code == "eng":
        return code
    try:
        proc = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True, text=True, timeout=10, env=_build_tesseract_env(), check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "eng"
    return code if code in proc.stdout.split() else "eng"


def _erase_ruling_lines(png_path: str) -> None:
    """Whiten long straight rules: tesseract drops whole table rows that are boxed in by them."""
    # Imported here: slow to load.
    try:
        from PIL import Image

        with Image.open(png_path) as opened:
            img = opened.convert("L")
        dpi_px = max(img.size) / 11.0  # pixels per inch on a letter-sized page

        def sweep(image, min_run: int):
            width, height = image.size
            src = image.tobytes()
            data = bytearray(src)
            run = re.compile(rb"[\x00-\xa0]{%d,}" % min_run)
            for y in range(height):
                for m in run.finditer(src, y * width, (y + 1) * width):
                    data[m.start():m.end()] = b"\xff" * (m.end() - m.start())
            return Image.frombytes("L", (width, height), bytes(data))

        img = sweep(img, max(60, int(dpi_px * 0.5)))
        img = sweep(img.transpose(Image.Transpose.TRANSPOSE), max(50, int(dpi_px * 0.4))).transpose(Image.Transpose.TRANSPOSE)
        img.save(png_path)
    except Exception:
        logger.debug("Could not remove ruling lines before OCR", exc_info=True)


def _rows_of(words: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["y0"] + w["y1"], w["x0"])):
        centre = (word["y0"] + word["y1"]) / 2
        if rows and rows[-1][0]["y0"] <= centre <= rows[-1][0]["y1"]:
            rows[-1].append(word)
        else:
            rows.append([word])
    return [sorted(r, key=lambda w: w["x0"]) for r in rows]


def _widest_gap(words: list[dict], lo: str, hi: str) -> tuple[float, float]:
    """(size, middle) of the widest strip along one axis that no word touches."""
    best = (0.0, 0.0)
    reach = None
    for word in sorted(words, key=lambda w: w[lo]):
        if reach is not None and word[lo] - reach > best[0]:
            best = (word[lo] - reach, (word[lo] + reach) / 2)
        reach = word[hi] if reach is None else max(reach, word[hi])
    return best


def layout_order(words: list[dict], depth: int = 0) -> list[list[dict]]:
    """Group positioned words into lines in reading order (a recursive XY cut).

    A region is read as two columns only when both sides hold running text, so that the
    cells of a table stay together as rows.
    """
    if not words:
        return []
    heights = sorted(w["y1"] - w["y0"] for w in words)
    height = max(1.0, heights[len(heights) // 2])
    if depth < 24:
        gap, middle = _widest_gap(words, "x0", "x1")
        if gap > height * 1.2:
            left = [w for w in words if w["x0"] < middle]
            right = [w for w in words if w["x0"] >= middle]
            sides = [_rows_of(left), _rows_of(right)]
            if all(len(rows) >= 2 and sorted(len(r) for r in rows)[len(rows) // 2] >= 4 for rows in sides):
                return layout_order(left, depth + 1) + layout_order(right, depth + 1)
        gap, middle = _widest_gap(words, "y0", "y1")
        if gap > height * 0.6:
            top = [w for w in words if w["y0"] < middle]
            bottom = [w for w in words if w["y0"] >= middle]
            return layout_order(top, depth + 1) + layout_order(bottom, depth + 1)
    return _rows_of(words)


def _parse_tsv(tsv: str) -> list[dict]:
    words: list[dict] = []
    for line in tsv.splitlines()[1:]:
        cells = line.split("\t")
        if len(cells) < 12 or cells[0] != "5" or not cells[11].strip():
            continue
        try:
            left, top, width, height, conf = (float(c) for c in cells[6:11])
        except ValueError:
            continue
        text = cells[11].strip().strip("|")  # remnants of table rules
        if not text:
            continue
        words.append({"text": text, "x0": left, "y0": top, "x1": left + width, "y1": top + height, "conf": conf})
    return words


def _ocr_single_image(png_path: str, timeout: int = 45, lang: str = "eng", words_out: list | None = None) -> str:
    """Run tesseract on one rendered page. The caller must already hold the document's OCR slot.

    ``words_out``, when given, receives the recognised words with their pixel boxes in reading order.
    """
    _erase_ruling_lines(png_path)
    try:
        proc = subprocess.run(
            ["tesseract", png_path, "stdout", "-l", lang, "--psm", "3", "tsv"],
            capture_output=True,
            text=True,
            timeout=max(1, int(timeout)),
            env=_build_tesseract_env(),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ""
    if proc.returncode != 0:
        return ""
    out = proc.stdout or ""
    if not out.startswith("level\t"):
        return out
    words = [w for w in _parse_tsv(out) if w["conf"] >= _NOISE_WORD_CONFIDENCE]
    lines = layout_order(words)
    if words_out is not None:
        words_out.extend(w for line in lines for w in line)
    return "\n".join(" ".join(w["text"] for w in line) for line in lines)


@contextmanager
def _ocr_document_slot(already_held: bool = False):
    """Hold one tenant slot and one global OCR slot for a whole document; yields False if none frees up in time."""
    if already_held:
        yield True
        return


    tenant_slug = tenancy.get_current_tenant_slug() or "default"
    give_up_at = time.monotonic() + OCR_SLOT_WAIT_SECONDS
    while not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        if time.monotonic() >= give_up_at:
            yield False
            return
        time.sleep(0.2)
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(timeout=max(0.0, give_up_at - time.monotonic())):
            yield False
            return
        try:
            yield True
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)


def _page_has_only_text(page) -> bool:
    """True when a page holds no images or drawings, so there is nothing for OCR to add."""
    try:
        return not page.get_images() and not page.get_drawings()
    except Exception:
        logger.debug("Could not inspect a page for images", exc_info=True)
        return False


class _Extraction:
    """What has been read from one document so far."""

    def __init__(self) -> None:
        self.pages_text: list[str] = []
        self.line_styles: dict[str, dict] = {}
        self.toc: list[list] = []
        self.warnings: list[str] = []
        self.body_font_size = 11.0
        self.used_ocr = False
        self.ocr_pages: list[int] = []
        self.ocr_reasons: set[str] = set()
        self.unread_pages: list[int] = []
        self.ocr_words: dict[int, list[dict]] = {}
        self.low_confidence: list[int] = []

    def note_unread(self, pages: list[int], reason: str) -> None:
        if pages:
            self.unread_pages.extend(pages)
            label = "Page" if len(pages) == 1 else "Pages"
            self.warnings.append(f"{label} {format_page_list(pages)} could not be read: {reason}")

    def result(self) -> dict:
        return {
            "pages_text": self.pages_text,
            "page_count": len(self.pages_text),
            "toc": self.toc,
            "line_styles": self.line_styles,
            "body_font_size": self.body_font_size,
            "used_ocr": self.used_ocr,
            "ocr_pages": self.ocr_pages,
            "ocr_reason": ", ".join(sorted(self.ocr_reasons)) if self.ocr_reasons else "",
            "unread_pages": sorted(set(self.unread_pages)),
            "warnings": self.warnings,
            "ocr_words": self.ocr_words,
            "low_confidence_pages": sorted(self.low_confidence),
        }


def _layout_line(ln: dict, font_sizes: Counter[float]) -> dict | None:
    """One line's text and style, counting its size towards the body font."""
    spans = ln.get("spans", [])
    if not spans:
        return None
    ltext = "".join(sp.get("text", "") for sp in spans).strip()
    if not ltext:
        return None
    max_sz = max((float(sp.get("size", 0) or 0) for sp in spans), default=0.0)
    is_bold = any(
        bool((sp.get("flags", 0) or 0) & 16)
        or "bold" in str(sp.get("font", "")).lower()
        for sp in spans
    )
    x0 = float((ln.get("bbox") or [0])[0])
    if len(ltext) >= 20 and max_sz > 0:
        font_sizes[round(max_sz, 1)] += len(ltext)
    return {"text": ltext, "size": round(max_sz, 1), "bold": is_bold, "x0": round(x0, 1)}


def _page_layout_lines(page, font_sizes: Counter[float]) -> list[dict]:
    """The page's styled lines; a page whose layout cannot be read keeps the lines read before the fault."""
    p_lines: list[dict] = []
    try:
        pdata = page.get_text("dict")
        for blk in pdata.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                if line := _layout_line(ln, font_sizes):
                    p_lines.append(line)
    except Exception:
        logger.warning("Could not read the layout of a page", exc_info=True)
    return p_lines


def _read_text_layer(out: _Extraction, doc) -> None:
    """Fill in each page's text and the style of each distinct line."""
    font_sizes: Counter[float] = Counter()
    raw_page_lines: list[list[dict]] = []

    for page in doc:
        out.pages_text.append((page.get_text("text") or "").strip())
        raw_page_lines.append(_page_layout_lines(page, font_sizes))

    if font_sizes:
        out.body_font_size = float(font_sizes.most_common(1)[0][0])

    for p_lines in raw_page_lines:
        for ln in p_lines:
            norm_key = re.sub(r"\s+", " ", _normalize_raw_text(ln["text"])).strip().lower()
            if norm_key and norm_key not in out.line_styles:
                out.line_styles[norm_key] = {
                    "bold": ln["bold"],
                    "larger": ln["size"] >= (out.body_font_size + 1.0),
                    "size": ln["size"],
                    "x0": ln["x0"],
                }


def _pages_to_ocr(doc, pages_text: list[str]) -> list[tuple[int, str]]:
    flagged: list[tuple[int, str]] = []
    for idx, txt in enumerate(pages_text):
        need, reason = page_needs_ocr(txt)
        if need and not (reason == "empty_text" and _page_has_only_text(doc[idx])):
            flagged.append((idx, reason))
    return flagged


class _PageOcr:
    """Renders and reads scanned pages on worker threads, within one shared time budget."""

    def __init__(self, out: _Extraction, doc, fitz_mod, tmpdir: str, language: str, with_words: bool) -> None:

        self.out = out
        self.doc = doc
        self.fitz_mod = fitz_mod
        self.tmpdir = tmpdir
        self.with_words = with_words
        self.tenant_slug, self.tenant_schema = tenancy.get_current_tenant_slug(), get_current_tenant_schema()
        self.ocr_lang = tesseract_language(language) if language else "eng"
        self.ocr_deadline = time.monotonic() + MAX_OCR_SECONDS
        self.render_lock = threading.Lock()
        self.over_budget: list[int] = []
        self.degenerate: list[int] = []

    def task(self, item: tuple[int, str]) -> str:

        # Worker threads do not inherit context variables, so set the tenant explicitly.
        with tenant_context(self.tenant_slug, self.tenant_schema):
            return self.read_page(item[0])

    def render(self, p_idx: int, img_path: str) -> float | None:
        """Save the page as an image and return its scale, or None if it was not rendered."""
        with self.render_lock:
            if time.monotonic() >= self.ocr_deadline:
                self.over_budget.append(p_idx + 1)
                return None
            page_obj = self.doc[p_idx]
            rect = page_obj.rect
            scale = _compute_ocr_scale(float(rect.width), float(rect.height))
            if scale is None:
                self.degenerate.append(p_idx + 1)
                return None
            pix = page_obj.get_pixmap(
                matrix=self.fitz_mod.Matrix(scale, scale),
                colorspace=self.fitz_mod.csGRAY,
            )
            pix.save(img_path)
        return scale

    def read_page(self, p_idx: int) -> str:
        img_path = os.path.join(self.tmpdir, f"page_{p_idx}.png")
        scale = self.render(p_idx, img_path)
        if scale is None:
            return ""
        try:
            rem_sec = max(1, min(45, int(self.ocr_deadline - time.monotonic()) + 1))
            extra: dict = {}
            words: list[dict] = []
            if self.ocr_lang != "eng":
                extra["lang"] = self.ocr_lang
            if self.with_words:
                extra["words_out"] = words
            text = _ocr_single_image(img_path, timeout=rem_sec, **extra)
            if words:
                self.keep_words(p_idx, words, scale)
            return text
        finally:
            try:
                if os.path.exists(img_path):
                    os.unlink(img_path)
            except OSError:
                pass

    def keep_words(self, p_idx: int, words: list[dict], scale: float) -> None:
        if sum(w["conf"] for w in words) / len(words) < _LOW_CONFIDENCE_PAGE:
            self.out.low_confidence.append(p_idx + 1)
        for w in words:
            for key in ("x0", "y0", "x1", "y1"):
                w[key] /= scale
        self.out.ocr_words[p_idx] = words


def _apply_ocr_results(out: _Extraction, flagged: list[tuple[int, str]], results: list[str], ocr: _PageOcr) -> None:
    no_text: list[int] = []
    for (p_idx, reason), ocr_txt in zip(flagged, results, strict=False):
        clean_ocr = ocr_txt.strip()
        if clean_ocr:
            out.pages_text[p_idx] = clean_ocr
            out.used_ocr = True
            out.ocr_pages.append(p_idx + 1)
            out.ocr_reasons.add(reason)
        elif p_idx + 1 not in ocr.over_budget and p_idx + 1 not in ocr.degenerate:
            no_text.append(p_idx + 1)
    out.note_unread(ocr.degenerate, "invalid page dimensions.")
    out.note_unread(ocr.over_budget, "OCR time budget exceeded.")
    out.note_unread(no_text, "OCR found no readable text.")
    if out.low_confidence:
        out.warnings.append(
            f"OCR was not sure of the text on page(s) {format_page_list(out.low_confidence)}. "
            "Compare those pages with the original."
        )


def _ocr_scanned_pages(
    out: _Extraction, doc, fitz_mod, *, enable_ocr: bool, ocr_slot_held: bool, language: str, with_words: bool
) -> None:
    """Replace the text of scanned pages with OCR, or record why they could not be read."""
    flagged = _pages_to_ocr(doc, out.pages_text)
    if not flagged:
        return
    if not enable_ocr:
        out.note_unread([i + 1 for i, _ in flagged], "they look scanned and OCR was turned off.")
        return
    if not _tesseract_available():
        out.note_unread(
            [i + 1 for i, _ in flagged],
            "scanned or custom-font pages need tesseract OCR, which is unavailable on host.",
        )
        return
    with _ocr_document_slot(ocr_slot_held) as has_slot:
        if not has_slot:
            out.note_unread(
                [i + 1 for i, _ in flagged],
                "the OCR service was busy with other documents. Please try again shortly.",
            )
            return
        out.note_unread(
            [i + 1 for i, _ in flagged[MAX_OCR_PAGES:]],
            f"OCR reads at most {MAX_OCR_PAGES} scanned pages per document.",
        )
        flagged = flagged[:MAX_OCR_PAGES]
        with tempfile.TemporaryDirectory(prefix="dh_ocr_") as tmpdir:
            ocr = _PageOcr(out, doc, fitz_mod, tmpdir, language, with_words)
            max_workers = min(2, max(1, len(flagged)))
            with ThreadPoolExecutor(max_workers=max_workers) as ex:
                results = list(ex.map(ocr.task, flagged))
        _apply_ocr_results(out, flagged, results, ocr)


def _read_with_pymupdf(out: _Extraction, fitz_mod, raw_bytes: bytes, **ocr_options) -> None:
    doc = fitz_mod.open(stream=raw_bytes, filetype="pdf")
    try:
        try:
            out.toc = doc.get_toc(simple=True) or []
        except Exception:
            logger.debug("Could not read the table of contents", exc_info=True)
            out.toc = []

        if len(doc) > 1000:
            raise ValueError(f"PDF exceeds maximum supported page count ({len(doc)} > 1000)")

        _read_text_layer(out, doc)
        _ocr_scanned_pages(out, doc, fitz_mod, **ocr_options)
    finally:
        doc.close()


def _read_with_pypdf(out: _Extraction, raw_bytes: bytes) -> None:
    """Text only, for a host without PyMuPDF."""
    # Imported here: slow to load.
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw_bytes))
    if len(reader.pages) > 1000:
        raise ValueError(f"PDF exceeds maximum supported page count ({len(reader.pages)} > 1000)")
    out.pages_text = [(p.extract_text() or "").strip() for p in reader.pages]
    out.note_unread(
        [i + 1 for i, txt in enumerate(out.pages_text) if page_needs_ocr(txt)[0]],
        "they look scanned and OCR is unavailable on host.",
    )


def extract_pdf_document(
    raw_bytes: bytes,
    enable_ocr: bool = True,
    ocr_slot_held: bool = False,
    language: str = "",
    with_words: bool = False,
) -> dict:
    """Extract per-page text, layout metadata, PDF TOC, and optional Tesseract OCR fallback.

    ``unread_pages`` lists the 1-based pages whose text is missing or unreliable; each is also
    named in ``warnings``. Pass ``ocr_slot_held=True`` when the caller already holds the OCR slot.
    ``language`` is the document's language tag. With ``with_words``, ``ocr_words`` maps each
    0-based OCR page to its words (boxes in PDF points of the displayed page).
    """
    out = _Extraction()

    fitz_mod = None
    # Imported here: slow to load.
    try:
        import pymupdf as _fitz  # PyMuPDF
        fitz_mod = _fitz
    except ImportError:
        fitz_mod = None

    if fitz_mod is not None:
        _read_with_pymupdf(
            out,
            fitz_mod,
            raw_bytes,
            enable_ocr=enable_ocr,
            ocr_slot_held=ocr_slot_held,
            language=language,
            with_words=with_words,
        )
    else:
        _read_with_pypdf(out, raw_bytes)

    return out.result()


def _strip_page_edges(pages: list[str]) -> list[str]:  # noqa: C901, PLR0912
    cleaned_pages: list[list[str]] = []
    edge_counts: Counter[str] = Counter()

    for page in pages:
        lines = [_normalize_raw_text(ln).strip() for ln in _normalize_raw_text(page).splitlines()]
        cleaned_pages.append(lines)

    if len(cleaned_pages) >= 3:
        for lines in cleaned_pages:
            non_empty = [ln for ln in lines if ln]
            seen_on_page: set[str] = set()
            for candidate in non_empty[:2] + non_empty[-2:]:
                if len(candidate) < 100 and not _is_structural_line(candidate):
                    seen_on_page.add(_edge_template(candidate))
            for tpl in seen_on_page:
                edge_counts[tpl] += 1

    min_repeat = max(2, (len(cleaned_pages) + 1) // 2) if len(cleaned_pages) >= 3 else len(cleaned_pages) + 1
    repeated_edges = {tpl for tpl, cnt in edge_counts.items() if cnt >= min_repeat and tpl}

    result_pages: list[str] = []
    for lines in cleaned_pages:
        non_empty_indices = [i for i, ln in enumerate(lines) if ln]
        edge_idx_set = set(non_empty_indices[:2] + non_empty_indices[-2:])
        kept: list[str] = []
        for idx, ln in enumerate(lines):
            if not ln:
                kept.append("")
                continue
            if any(rx.match(ln) for rx in _PAGE_HDR_PATTERNS[:2]):
                continue
            if idx in edge_idx_set:
                if any(rx.match(ln) for rx in _PAGE_HDR_PATTERNS[2:]):
                    continue
                if len(ln) < 100 and not _is_structural_line(ln) and _edge_template(ln) in repeated_edges:
                    continue
            kept.append(ln)
        result_pages.append("\n".join(kept))
    return result_pages


def _repair_ocr_section_numbers(text: str) -> str:
    """Repair sequence-aware OCR typos (e.g. 'l03.040.' -> '103.040.') and split inline headings."""
    if not text:
        return ""

    # Count clear dotted prefixes like 103. or 208A.
    prefix_counts: Counter[str] = Counter()
    for m in re.finditer(r"(?:^|\n|\.\s+|\"\s+)(\d{2,4}[A-Za-z]?)\.\d{2,4}[A-Za-z]?\.", text):
        prefix_counts[m.group(1).upper()] += 1
    active_prefixes = {p for p, c in prefix_counts.items() if c >= 2}

    def _fix_token(tok: str) -> str:
        t = tok.replace("l", "1").replace("I", "1").replace("|", "1").replace("O", "0").replace("o", "0")
        return t

    # Replace confusable OCR heading tokens (e.g. 'l03.040. COUNTY.') and force paragraph break before heading
    confusable_re = re.compile(
        r"(?:(?<=^)|(?<=\n)|(?<=\.\s)|(?<=\"\s)|(?<=;\s))\s*([lI|0-9]{2,4})\.(\d{2,4}[A-Za-z]?)\.(\s+[A-Z][A-Z0-9\s,&/'()-]{2,40}[.:])"
    )

    def _repl(m: re.Match) -> str:
        raw_pref = m.group(1)
        sub = m.group(2)
        tail = m.group(3)
        fixed_pref = _fix_token(raw_pref)
        if not active_prefixes or fixed_pref.upper() in active_prefixes or any(ch in raw_pref for ch in "lI|Oo"):
            return f"\n\n{fixed_pref}.{sub}.{tail}"
        return m.group(0)

    repaired = confusable_re.sub(_repl, text)

    # Also break inline merged clean dotted headings (e.g. '...Village. 103.040. COUNTY.')
    if active_prefixes:
        inline_re = re.compile(
            r"(?<=[.\";])\s+(\d{2,4}[A-Za-z]?)\.(\d{2,4}[A-Za-z]?)\.(\s+[A-Z][A-Z0-9\s,&/'()-]{2,40}[.:])"
        )

        def _inline_repl(m: re.Match) -> str:
            if m.group(1).upper() in active_prefixes:
                return f"\n\n{m.group(1)}.{m.group(2)}.{m.group(3)}"
            return m.group(0)

        repaired = inline_re.sub(_inline_repl, repaired)

    return repaired


def clean_pdf_pages(pages_text: list[str]) -> str:  # noqa: C901, PLR0912, PLR0915
    """Clean extracted PDF pages: strip headers/footers, de-hyphenate, repair OCR numbers, and reflow."""
    if not pages_text:
        return ""
    stripped_pages = _strip_page_edges(pages_text)
    joined = "\n\n".join(p.strip() for p in stripped_pages if p.strip())
    if not joined:
        return ""

    # Dropped page headers can leave long blank runs behind
    joined = _collapse_long_whitespace(joined)
    # De-hyphenate soft line wraps across newlines, starting only at the beginning of a word
    joined = re.sub(r"(?<![a-z])([a-z]{2,})-\n([a-z]{2,})", r"\1\2", joined)
    joined = _repair_ocr_section_numbers(joined)

    paragraphs: list[str | list[str]] = []  # a list holds the rows of one table
    cur_parts: list[str] = []
    prev_non_empty = ""
    had_blank_line = False

    def flush() -> None:
        nonlocal cur_parts
        if cur_parts:
            text = re.sub(r"[ \t]{2,}", " ", " ".join(cur_parts)).strip()
            if text:
                paragraphs.append(text)
            cur_parts = []

    for raw_line in joined.splitlines():
        line = re.sub(r"[ \t]{2,}", " ", raw_line).strip()
        if not line:
            had_blank_line = True
            continue

        if _TABLE_ROW_RE.match(line):
            # Keep a Markdown table's rows on their own lines, together as one block
            if (
                prev_non_empty and _TABLE_ROW_RE.match(prev_non_empty) and not had_blank_line
                and paragraphs and isinstance(table := paragraphs[-1], list)
            ):
                table.append(line)
            else:
                flush()
                paragraphs.append([line])
            prev_non_empty = line
            had_blank_line = False
            continue

        if line.startswith("![") and "](" in line and line.endswith(")"):
            flush()
            paragraphs.append(line)
            prev_non_empty = line
            had_blank_line = True
            continue

        # Only a short run of lines can be a heading, so longer paragraphs need not be joined for every line
        cur_joined = " ".join(cur_parts) if len(cur_parts) <= _MAX_HEADING_CHARS else ""
        if _is_boundary_line(line, prev_non_empty):
            flush()
            cur_parts.append(line)
        elif cur_joined and _is_standalone_heading_text(cur_joined):
            # Keep multi-line ALL-CAPS heading together, otherwise flush before mixed-case body
            if line.isupper() and not line.endswith(".") and not _is_boundary_line(line, prev_non_empty):
                cur_parts.append(line)
            else:
                flush()
                cur_parts.append(line)
        elif had_blank_line and cur_parts and prev_non_empty.endswith((".", ":", ";", "?", "!", '"')):
            flush()
            cur_parts.append(line)
        else:
            cur_parts.append(line)

        prev_non_empty = line
        had_blank_line = False

    flush()
    return "\n\n".join(p if isinstance(p, str) else "\n".join(p) for p in paragraphs)


def extract_ordinance_metadata(text: str, filename: str = "") -> dict[str, str]:  # noqa: C901
    """Extract the most recent ordinance reference and ISO effective date from code text or filename."""
    ord_ref = ""
    matches = _ORD_NUM_RE.findall(text or "")
    if matches:
        num = matches[-1].replace("–", "-").strip()
        ord_ref = f"Ord. {num}"

    eff_date = ""
    month_matches = list(_DATE_MONTH_RE.finditer(text or ""))
    if month_matches:
        m = month_matches[-1]
        try:
            dt = datetime.strptime(f"{m.group(1)} {int(m.group(2))} {m.group(3)}", "%B %d %Y")
            eff_date = dt.date().isoformat()
        except ValueError:
            pass

    if not eff_date:
        for src in (text or "", filename or ""):
            for m in _DATE_NUM_RE.finditer(src):
                token = m.group(1).replace(".", "-").replace("/", "-")
                for fmt in ("%Y-%m-%d", "%m-%d-%Y", "%m-%d-%y"):
                    try:
                        eff_date = datetime.strptime(token, fmt).date().isoformat()
                        break
                    except ValueError:
                        continue
                if eff_date:
                    break
            if eff_date:
                break

    return {"ordinance_ref": ord_ref, "effective_date": eff_date}


def count_subsections(body: str) -> int:
    """Count distinct numbered subsections or subdivisions in formatted code body text."""
    cnt = 0
    for block in re.split(r"\n\n+", body or ""):
        b = block.strip()
        if not b:
            continue
        if (
            _DOTTED_3PART_LINE_RE.match(b)
            or _DOTTED_SERIES_LINE_RE.match(b)
            or _HYPHEN_SEC_LINE_RE.match(b)
            or _PREFIXED_SEC_LINE_RE.match(b)
            or _SUBD_RE.match(b)
        ):
            cnt += 1
    return cnt


def chapter_prefix_for_section(sec_num: str) -> str:
    clean = (sec_num or "").strip()
    if "-" in clean and clean.split("-", 1)[0].isdigit():
        return f"Ch. {clean.split('-', 1)[0]}"
    m3 = re.match(r"^(\d{1,3})\.\d{1,3}\.\d+", clean)
    if m3:
        return f"Ch. {m3.group(1)}"
    md = re.match(r"^(\d{1,3})\.\d{2,4}", clean)
    if md:
        return f"Ch. {md.group(1)}"
    m = re.match(r"^(\d)\d{2}[A-Za-z]?$", clean)
    if m:
        return f"{m.group(1)}XX"
    return "General"


def _humanize_slug(slug: str) -> str:
    txt = re.sub(r"[-_]?v?\d{4}[.-]\d{2}[.-]\d{2}(?:-\d+)?$", "", slug or "", flags=re.IGNORECASE)
    txt = re.sub(r"-\d+$", "", txt)
    txt = txt.replace("-", " ").replace("_", " ").strip()
    txt = re.sub(r"^Series\s+", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt:
        return ""
    words = txt.split(" ")
    return " ".join(w.lower() if (idx > 0 and w.lower() in _MINOR_TITLE_WORDS) else w for idx, w in enumerate(words))


def infer_section_info_from_filename(filename: str) -> dict[str, str]:
    """Infer chapter prefix, section number, and human-readable title from a filename."""
    base = os.path.basename(filename or "").rsplit(".", 1)[0].strip()
    if not base:
        return {"chapter_prefix": "General", "chapter_title": "", "section_number": "", "title": ""}

    m = re.match(r"^(?:Section|Sec)[_-]?(\d+(?:[-.]\d+)?[A-Za-z]?)[_-]+(.+)$", base, re.IGNORECASE)
    if m:
        sec_num = m.group(1).upper() if m.group(1)[-1:].isalpha() else m.group(1)
        title = _humanize_slug(m.group(2))
        return {
            "chapter_prefix": chapter_prefix_for_section(sec_num),
            "chapter_title": "",
            "section_number": sec_num,
            "title": title,
        }

    m = re.match(r"^(?:Chapter|Ch)[_-]?([0-9IVXLCM]+[A-Za-z]?)[_-]*(.*)$", base, re.IGNORECASE)
    if m:
        ch_num = m.group(1)
        return {
            "chapter_prefix": f"Ch. {ch_num}",
            "chapter_title": _humanize_slug(m.group(2)),
            "section_number": "",
            "title": "",
        }

    m = re.search(r"(\d{3}[A-Za-z]?)$", base)
    if m:
        sec_num = m.group(1)
        return {
            "chapter_prefix": chapter_prefix_for_section(sec_num),
            "chapter_title": "",
            "section_number": sec_num,
            "title": "",
        }

    return {
        "chapter_prefix": "General",
        "chapter_title": "",
        "section_number": "",
        "title": _humanize_slug(base),
    }


