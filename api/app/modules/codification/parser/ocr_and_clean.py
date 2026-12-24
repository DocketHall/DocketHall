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

"""Cleaning the text of a city code's PDF, and reading what its lines and file names say."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import os
import re

from ....pdf.ocr import PAGE_NUMBER_PATTERNS, collapse_long_whitespace, normalize_raw_text

_PAGE_HDR_PATTERNS = [
    *PAGE_NUMBER_PATTERNS,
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


def _strip_page_edges(pages: list[str]) -> list[str]:  # noqa: C901, PLR0912
    cleaned_pages: list[list[str]] = []
    edge_counts: Counter[str] = Counter()

    for page in pages:
        lines = [normalize_raw_text(ln).strip() for ln in normalize_raw_text(page).splitlines()]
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
    joined = collapse_long_whitespace(joined)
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


