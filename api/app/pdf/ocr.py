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

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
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
from ..untrusted_text import storable_text
from .check_worker import format_page_list
from .limits import _PDF_OCR_SEMAPHORE, _TENANT_OCR_LIMITER
from .separate_process import WORKER, PdfJobError, UnreadablePdfError, run_job
from .typesetting import normalize_pdf_text

logger = logging.getLogger(__name__)

MAX_OCR_PAGES = env_settings.max_ocr_pages
MAX_OCR_SECONDS = env_settings.max_ocr_seconds
OCR_SLOT_WAIT_SECONDS = env_settings.ocr_slot_wait_seconds
_MAX_OCR_PIXEL_SIDE = 3500
_MAX_OCR_PIXEL_AREA = 12_000_000
_DEFAULT_OCR_DPI = 200
_PAGE_IMAGE_SECONDS = 30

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
_UNSURE_WORD_CONFIDENCE = 60.0
_WORDS_NAMED_IN_WARNING = 8
_NOISE_WORD_CONFIDENCE = 30.0
_CHECK_ORIENTATION_BELOW = 80.0  # a page read this badly may be lying on its side
_MIN_ORIENTATION_CONFIDENCE = 2.0
_MANY_WORDS_DROPPED = 0.2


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


def _is_turned(png_path: str, timeout: float) -> bool:
    """Whether the page image lies on its side or upside down, as far as tesseract can tell."""
    try:
        proc = subprocess.run(
            ["tesseract", png_path, "stdout", "--psm", "0"],
            capture_output=True, text=True, timeout=max(1.0, timeout), env=_build_tesseract_env(), check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    found = dict(re.findall(r"^(Rotate|Orientation confidence): ([\d.]+)", proc.stdout or "", re.MULTILINE))
    return float(found.get("Rotate", 0)) != 0 and float(found.get("Orientation confidence", 0)) >= _MIN_ORIENTATION_CONFIDENCE


def _ocr_single_image(
    png_path: str, timeout: int = 45, lang: str = "eng", words_out: list | None = None, found: set[str] | None = None
) -> str:
    """Run tesseract on one rendered page. The caller must already hold the document's OCR slot.

    ``words_out``, when given, receives the recognised words with their pixel boxes in reading order. ``found``
    receives "turned" for a page that is not upright, which then has no text, and "dropped" when many words were noise.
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
    read = _parse_tsv(out)
    words = [w for w in read if w["conf"] >= _NOISE_WORD_CONFIDENCE]
    # Tesseract reads a turned page as nonsense, which must not be saved as its text
    # Sideways lines can be read well but come out in the wrong order: their word boxes are tall
    long_words = [w for w in words if len(w["text"]) >= 4]
    doubtful = read and (
        not words
        or sum(w["conf"] for w in words) / len(words) < _CHECK_ORIENTATION_BELOW
        or sum(w["y1"] - w["y0"] > w["x1"] - w["x0"] for w in long_words) * 2 > len(long_words)
    )
    if doubtful and _is_turned(png_path, timeout):
        if found is not None:
            found.add("turned")
        return ""
    if found is not None and len(read) - len(words) > len(read) * _MANY_WORDS_DROPPED:
        found.add("dropped")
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
        self.unsure_words: dict[int, list[str]] = {}
        self.notes: list[str] = []  # also in warnings; a repair shows these to the person who asked for it

    def note(self, message: str) -> None:
        self.notes.append(message)
        self.warnings.append(message)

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
            "low_confidence_pages": sorted({*self.low_confidence, *self.unsure_words}),
            "unsure_words": self.unsure_words,
            "notes": self.notes,
        }


def _read_text_layer(out: _Extraction, raw_bytes: bytes) -> list[dict]:
    """Fill in each page's text and the style of each distinct line. Returns what is known about each page."""
    read, _ = run_job(WORKER, "text", raw_bytes)
    out.toc = read["toc"]
    out.pages_text = [page["text"] for page in read["pages"]]
    if read["body_font_size"]:
        out.body_font_size = read["body_font_size"]
    for ln in read["lines"]:
        norm_key = re.sub(r"\s+", " ", normalize_raw_text(ln["text"])).strip().lower()
        if norm_key and norm_key not in out.line_styles:
            out.line_styles[norm_key] = {
                "bold": ln["bold"],
                "larger": ln["size"] >= (out.body_font_size + 1.0),
                "size": ln["size"],
                "x0": ln["x0"],
            }
    return read["pages"]


def _pages_to_ocr(pages: list[dict]) -> list[tuple[int, str]]:
    flagged: list[tuple[int, str]] = []
    for idx, page in enumerate(pages):
        need, reason = page_needs_ocr(page["text"])
        if need and not (reason == "empty_text" and page["only_text"]):
            flagged.append((idx, reason))
    return flagged


class _PageOcr:
    """Renders and reads scanned pages on worker threads, within one shared time budget."""

    def __init__(
        self, out: _Extraction, raw_bytes: bytes, pages: list[dict], tmpdir: str, language: str, with_words: bool
    ) -> None:
        self.out = out
        self.pages = pages
        self.tmpdir = tmpdir
        self.pdf_path = os.path.join(tmpdir, "document.pdf")
        with open(self.pdf_path, "wb") as pdf:
            pdf.write(raw_bytes)
        self.with_words = with_words
        self.tenant_slug, self.tenant_schema = tenancy.get_current_tenant_slug(), get_current_tenant_schema()
        self.ocr_lang = tesseract_language(language) if language else "eng"
        self.ocr_deadline = time.monotonic() + MAX_OCR_SECONDS
        self.render_lock = threading.Lock()
        self.over_budget: list[int] = []
        self.degenerate: list[int] = []
        self.undrawn: list[int] = []
        self.turned: list[int] = []
        self.dropped: list[int] = []

    def task(self, item: tuple[int, str]) -> str:

        # Worker threads do not inherit context variables, so set the tenant explicitly.
        with tenant_context(self.tenant_slug, self.tenant_schema):
            return self.read_page(item[0])

    def render(self, p_idx: int, img_path: str) -> float | None:
        """Save the page as an image and return its scale, or None if it was not rendered."""
        with self.render_lock:
            seconds_left = self.ocr_deadline - time.monotonic()
            if seconds_left <= 0:
                self.over_budget.append(p_idx + 1)
                return None
            scale = _compute_ocr_scale(*self.pages[p_idx]["size"])
            if scale is None:
                self.degenerate.append(p_idx + 1)
                return None
            try:
                _, png = run_job(
                    WORKER, "page_image", seconds=min(_PAGE_IMAGE_SECONDS, seconds_left + 1), wait_for_slot=False,
                    path=self.pdf_path, page=p_idx, scale=scale,
                )
            except (PdfJobError, UnreadablePdfError):
                (self.over_budget if time.monotonic() >= self.ocr_deadline else self.undrawn).append(p_idx + 1)
                return None
        with open(img_path, "wb") as image:
            image.write(png)
        return scale

    def read_page(self, p_idx: int) -> str:
        img_path = os.path.join(self.tmpdir, f"page_{p_idx}.png")
        scale = self.render(p_idx, img_path)
        if scale is None:
            return ""
        try:
            rem_sec = max(1, min(45, int(self.ocr_deadline - time.monotonic()) + 1))
            words: list[dict] = []
            found: set[str] = set()
            text = _ocr_single_image(img_path, timeout=rem_sec, lang=self.ocr_lang, words_out=words, found=found)
            if "turned" in found:
                self.turned.append(p_idx + 1)
            if "dropped" in found:
                self.dropped.append(p_idx + 1)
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
        unsure = [w["text"] for w in words if w["conf"] < _UNSURE_WORD_CONFIDENCE and any(c.isalnum() for c in w["text"])]
        if unsure:
            self.out.unsure_words[p_idx + 1] = unsure
        if not self.with_words:
            return
        for w in words:
            for key in ("x0", "y0", "x1", "y1"):
                w[key] /= scale
        self.out.ocr_words[p_idx] = words


def _apply_ocr_results(out: _Extraction, flagged: list[tuple[int, str]], results: list[str], ocr: _PageOcr) -> None:
    no_text: list[int] = []
    not_drawn = {*ocr.over_budget, *ocr.degenerate, *ocr.undrawn, *ocr.turned}
    for (p_idx, reason), ocr_txt in zip(flagged, results, strict=False):
        clean_ocr = storable_text(ocr_txt).strip()
        if clean_ocr:
            out.pages_text[p_idx] = clean_ocr
            out.used_ocr = True
            out.ocr_pages.append(p_idx + 1)
            out.ocr_reasons.add(reason)
        elif p_idx + 1 not in not_drawn:
            no_text.append(p_idx + 1)
    out.note_unread(ocr.degenerate, "invalid page dimensions.")
    out.note_unread(ocr.undrawn, "too complex or damaged to draw for OCR.")
    out.note_unread(ocr.over_budget, "OCR time budget exceeded.")
    out.note_unread(no_text, "OCR found no readable text.")
    if ocr.turned:
        turned = sorted(ocr.turned)
        out.unread_pages.extend(turned)
        out.note(
            f"The scan of page(s) {format_page_list(turned)} is sideways or upside down, so it was not read. "
            "Turn it upright, then upload the file again."
        )
    if ocr.dropped:
        out.note(f"Some words on page(s) {format_page_list(ocr.dropped)} could not be read and were left out.")
    doubtful = sorted({*out.low_confidence, *out.unsure_words})
    if doubtful:
        words = [storable_text(w) for page in sorted(out.unsure_words) for w in out.unsure_words[page]][:_WORDS_NAMED_IN_WARNING]
        named = f" It may have misread: {', '.join(words)}." if words else ""
        out.warnings.append(
            f"OCR was not sure of the text on page(s) {format_page_list(doubtful)}.{named} "
            "Compare those pages with the original."
        )


def _ocr_scanned_pages(
    out: _Extraction, raw_bytes: bytes, pages: list[dict], *,
    enable_ocr: bool, ocr_slot_held: bool, language: str, with_words: bool,
) -> None:
    """Replace the text of scanned pages with OCR, or record why they could not be read."""
    flagged = _pages_to_ocr(pages)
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
            ocr = _PageOcr(out, raw_bytes, pages, tmpdir, language, with_words)
            if ocr.ocr_lang == "eng" and language.strip() and language.strip().lower().split("-")[0].split("_")[0] != "en":
                out.note(f"OCR cannot read the language \"{storable_text(language.strip())}\", so it read the scan as English.")
            max_workers = min(2, max(1, len(flagged)))
            with ThreadPoolExecutor(max_workers=max_workers) as ex:
                results = list(ex.map(ocr.task, flagged))
        _apply_ocr_results(out, flagged, results, ocr)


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

    The file itself is read only in separate processes; see ``run_job`` for what this raises.
    """
    out = _Extraction()
    pages = _read_text_layer(out, raw_bytes)
    _ocr_scanned_pages(
        out, raw_bytes, pages,
        enable_ocr=enable_ocr, ocr_slot_held=ocr_slot_held, language=language, with_words=with_words,
    )
    return out.result()
