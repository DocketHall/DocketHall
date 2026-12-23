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

"""Reading the text and layout of a PDF, with OCR for scanned pages."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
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

from .. import tenancy
from ..env import settings as env_settings
from ..tenancy import get_current_tenant_schema, tenant_context
from .check_worker import format_page_list
from .limits import _PDF_OCR_SEMAPHORE, _TENANT_OCR_LIMITER
from .typesetting import normalize_pdf_text

logger = logging.getLogger(__name__)

MAX_OCR_PAGES = env_settings.max_ocr_pages
MAX_OCR_SECONDS = env_settings.max_ocr_seconds
OCR_SLOT_WAIT_SECONDS = env_settings.ocr_slot_wait_seconds
_MAX_OCR_PIXEL_SIDE = 3500
_MAX_OCR_PIXEL_AREA = 12_000_000
_DEFAULT_OCR_DPI = 200

PAGE_NUMBER_PATTERNS = [
    re.compile(r"^Code\s+\d+[A-Za-z]?\s*[-–—]\s*page\s+\d+.*$", re.IGNORECASE),
    re.compile(r"^Page\s+\d+(?:\s+of\s+\d+)?$", re.IGNORECASE),
    re.compile(r"^[-–—]?\s*\d{1,4}\s*[-–—]?$"),
]

_SLASH_GLYPH_RE = re.compile(r"/i?\d+\b")
_CID_TOKEN_RE = re.compile(r"\(cid:\d+\)")
_ENGLISH_WORD_RE = re.compile(r"\b[A-Za-z]{3,25}\b")

# Patterns may retry from each character of a run of whitespace, so runs are kept short first.
_LONG_WHITESPACE_RE = re.compile(r"(?<!\s)\s{100,}")


def collapse_long_whitespace(text: str) -> str:
    """Shorten very long runs of whitespace. Reflowing would reduce them to one space or one blank line anyway."""

    def _shorten(match: re.Match[str]) -> str:
        line_breaks = len(f"x{match.group(0)}x".splitlines()) - 1
        return "\n" * min(line_breaks, 2) or " "

    return _LONG_WHITESPACE_RE.sub(_shorten, text)


def normalize_raw_text(raw: str) -> str:

    txt = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    txt = txt.replace("\xa0", " ").replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\t", " ")
    txt = collapse_long_whitespace(normalize_pdf_text(txt))
    # Collapse OCR/kerning single-letter spaces in all-caps headings like "C OMPLIANCE" -> "COMPLIANCE"
    txt = re.sub(r"\b([A-Z])\s+([A-Z]{3,})\b", r"\1\2", txt)
    return txt


def page_needs_ocr(text: str) -> tuple[bool, str]:
    """Detect empty/scanned pages or broken-CMap glyph strings needing raster OCR."""
    raw = normalize_raw_text(text)
    stripped = re.sub(r"\s+", " ", raw).strip()
    if not stripped or len(stripped) < 25:
        return (True, "empty_text")
    if len(stripped) < 120 and any(rx.match(stripped) for rx in PAGE_NUMBER_PATTERNS):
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
            norm_key = re.sub(r"\s+", " ", normalize_raw_text(ln["text"])).strip().lower()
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
