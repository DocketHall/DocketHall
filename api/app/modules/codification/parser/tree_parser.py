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
import hashlib
import re

from ....env import settings as env_settings

MAX_OCR_PAGES = env_settings.max_ocr_pages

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



from ....pdf.ocr import extract_pdf_document
from .ocr_and_clean import (
    chapter_prefix_for_section,
    smart_title,
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    infer_section_info_from_filename,
)

def _is_toc_block(paragraph: str) -> bool:
    return len(paragraph) < 220 and bool(_TOC_DOTS_RE.search(paragraph))


def _strip_toc_blocks(paragraphs: list[str]) -> list[str]:
    return [p for p in paragraphs if not _is_toc_block(p)]


def _split_heading_and_body(rest: str) -> tuple[str, str]:
    """Extract clean title and inline body remainder from a section header's rest text."""
    r = (rest or "").strip()
    if not r:
        return ("", "")

    hm = _CAPS_INLINE_HEAD_RE.match(r)
    if hm:
        return (smart_title(hm.group(1)), (hm.group(2) or "").strip())

    hm = _PUNCT_HEAD_RE.match(r)
    if hm:
        return (smart_title(hm.group(1)), (hm.group(2) or "").strip())

    hm = _CAPS_ONLY_HEAD_RE.match(r)
    if hm:
        return (smart_title(hm.group(1)), "")

    if len(r) <= 95:
        return (smart_title(r.rstrip(".:")), "")

    parts = re.split(r"(?<=[.:])\s+", r, maxsplit=1)
    if parts and len(parts[0]) <= 105:
        return (smart_title(parts[0].rstrip(".:")), parts[1].strip() if len(parts) > 1 else "")

    return (smart_title(r[:80].rstrip(".:")), r)


def _match_heading_for_scheme(block: str, scheme: str) -> tuple[str, str, str] | None:  # noqa: C901, PLR0912
    """Try matching a block as a child heading under a specific numbering scheme."""
    b = block.strip()
    if not b:
        return None

    if scheme == "dotted_3part":
        m = _DOTTED_3PART_LINE_RE.match(b)
        if not m:
            return None
        num, rest = m.group(1).strip(), (m.group(2) or "").strip()
        if not rest or rest[0].islower():
            return None
        title, inline = _split_heading_and_body(rest)
        if not title:
            return None
        return (num, title, inline)

    if scheme == "dotted_series":
        m = _DOTTED_SERIES_LINE_RE.match(b)
        if not m:
            return None
        num, rest = m.group(1).strip(), (m.group(2) or "").strip()
        if not rest:
            return None
        # Reject ordinary prose/decimal values unless heading punctuation/ALL-CAPS/title-case is present
        if rest[0].islower():
            return None
        if (
            not (_CAPS_ONLY_HEAD_RE.match(rest) or _CAPS_INLINE_HEAD_RE.match(rest) or _PUNCT_HEAD_RE.match(rest))
            and (len(rest) > 90 or rest.endswith((".", ",")) and "." not in rest[:-1])
        ):
            return None
        title, inline = _split_heading_and_body(rest)
        if not title:
            return None
        return (num, title, inline)

    if scheme == "prefixed_sec":
        m = _PREFIXED_SEC_LINE_RE.match(b)
        if not m:
            return None
        num, rest = m.group(1).strip(), (m.group(2) or "").strip()
        if not rest:
            return (num, f"Section {num}", "")
        if rest[0].islower():
            return None
        title, inline = _split_heading_and_body(rest)
        return (num, title or f"Section {num}", inline)

    if scheme == "hyphen_sec":
        m = _HYPHEN_SEC_LINE_RE.match(b)
        if not m:
            return None
        num, rest = m.group(1).strip(), (m.group(2) or "").strip()
        title, inline = _split_heading_and_body(rest)
        if not title:
            return None
        return (num, title, inline)

    if scheme == "subdivision":
        m = _SUBD_RE.match(b)
        if not m:
            return None
        sub_n, rest = m.group(1).strip(), (m.group(2) or "").strip()
        if not rest or rest[0].islower():
            return None
        if not (_PUNCT_HEAD_RE.match(rest) or _CAPS_ONLY_HEAD_RE.match(rest) or _CAPS_INLINE_HEAD_RE.match(rest)):
            return None
        title, inline = _split_heading_and_body(rest)
        return (f"Subd. {sub_n}", title or f"Subdivision {sub_n}", inline)

    return None


def _build_children_for_scheme(  # noqa: C901
    paragraphs: list[str],
    scheme: str,
    parent_number: str = "",
) -> tuple[str, list[dict]]:
    # Pre-scan candidate matches for dotted_series so prefix filtering avoids stray decimals
    candidates: list[tuple[int, str, str, str]] = []
    for idx, p in enumerate(paragraphs):
        hit = _match_heading_for_scheme(p, scheme)
        if hit:
            candidates.append((idx, hit[0], hit[1], hit[2]))

    if scheme in ("dotted_series", "prefixed_sec", "dotted_3part") and candidates:
        pref_counts = Counter(re.split(r"[.-]", num, maxsplit=1)[0].upper() for _, num, _, _ in candidates)
        clean_parent = (parent_number or "").strip().upper()
        dom_pref = ""
        if clean_parent and pref_counts.get(clean_parent, 0) >= 2:
            dom_pref = clean_parent
        elif pref_counts and scheme == "dotted_series":
            top_pref, top_cnt = pref_counts.most_common(1)[0]
            if top_cnt >= 2 and top_cnt >= max(2, len(candidates) // 2):
                dom_pref = top_pref
        if dom_pref:
            candidates = [c for c in candidates if re.split(r"[.-]", c[1], maxsplit=1)[0].upper() == dom_pref]

    hit_by_idx = {idx: (num, title, inline) for idx, num, title, inline in candidates}
    preamble_blocks: list[str] = []
    children: list[dict] = []
    seen_nums: Counter[str] = Counter()
    cur_child: dict | None = None
    cur_blocks: list[str] = []

    def flush_child() -> None:
        nonlocal cur_child, cur_blocks
        if not cur_child:
            cur_blocks = []
            return
        body_txt = "\n\n".join(cur_blocks).strip()
        meta = extract_ordinance_metadata(body_txt)
        cur_child["body"] = body_txt
        cur_child["ordinance_ref"] = meta["ordinance_ref"]
        cur_child["effective_date"] = meta["effective_date"]
        cur_child["subsection_count"] = count_subsections(body_txt)
        children.append(cur_child)
        cur_child = None
        cur_blocks = []

    for idx, p in enumerate(paragraphs):
        if idx in hit_by_idx:
            flush_child()
            num, title, inline = hit_by_idx[idx]
            seen_nums[num.lower()] += 1
            uniq_num = num if seen_nums[num.lower()] == 1 else f"{num}-{seen_nums[num.lower()]}"
            cur_child = {
                "section_number": uniq_num,
                "node_type": "section",
                "article": "",
                "title": title,
                "summary": "",
                "body": "",
                "ordinance_ref": "",
                "effective_date": "",
                "subsection_count": 0,
                "children": [],
            }
            if inline:
                cur_blocks.append(inline)
        elif cur_child is None:
            preamble_blocks.append(p)
        else:
            cur_blocks.append(p)

    flush_child()
    return ("\n\n".join(preamble_blocks).strip(), children)


def _book_node(number: str, node_type: str, article: str, title: str) -> dict:
    """A chapter entry with nothing in it yet."""
    return {
        "section_number": number,
        "node_type": node_type,
        "article": article,
        "title": title,
        "summary": "",
        "body": "",
        "ordinance_ref": "",
        "effective_date": "",
        "subsection_count": 0,
        "children": [],
    }


def _best_numbering_scheme(paragraphs: list[str], parent_number: str) -> tuple[str, list[dict], str] | None:
    """The numbering format that splits the text best, preferring one numbered under the parent section."""
    clean_parent = (parent_number or "").strip().upper()
    scored_results: list[tuple[int, int, str, str, list[dict]]] = []
    schemes = ("dotted_3part", "dotted_series", "prefixed_sec", "hyphen_sec")
    for prio_idx, scheme in enumerate(schemes):
        preamble, children = _build_children_for_scheme(paragraphs, scheme, parent_number=parent_number)
        if len(children) >= 2:
            non_empty = sum(1 for c in children if c["body"] or c["title"])
            if non_empty >= 2:
                parent_hits = (
                    sum(1 for c in children if re.split(r"[.-]", c["section_number"], maxsplit=1)[0].upper() == clean_parent)
                    if clean_parent
                    else 0
                )
                scored_results.append((1 if parent_hits >= 2 else 0, -prio_idx, scheme, preamble, children))
    if scored_results:
        scored_results.sort(key=lambda t: (t[0], t[1]), reverse=True)
        _, _, best_scheme, best_pre, best_children = scored_results[0]
        return (best_pre, best_children, best_scheme)
    return None


def _typographic_headings(paragraphs: list[str], parent_number: str, line_meta: dict) -> dict[int, tuple[str, str, str]]:
    """Paragraphs opening with a number on a bold or larger line, by position: (number, title, inline text)."""
    typed_hits: dict[int, tuple[str, str, str]] = {}
    for idx, p in enumerate(paragraphs):
        m = re.match(r"^(\d{1,3})\.?\s+(.+)$", p)
        if not m:
            continue
        first_line = p.splitlines()[0]
        st = line_meta.get(re.sub(r"\s+", " ", first_line).strip().lower())
        if st and (st.get("bold") or st.get("larger")):
            num = m.group(1)
            sec_num = f"{parent_number}.{num}" if parent_number else num
            title, inline = _split_heading_and_body(m.group(2))
            if title:
                typed_hits[idx] = (sec_num, title, inline)
    return typed_hits


def _sections_at_headings(paragraphs: list[str], typed_hits: dict[int, tuple[str, str, str]]) -> tuple[list[str], list[dict]]:
    """Cut the text at the found headings: (text before the first, sections)."""
    pre: list[str] = []
    ch_list: list[dict] = []
    cur_c: dict | None = None
    cur_b: list[str] = []

    def close(section: dict) -> None:
        btxt = "\n\n".join(cur_b).strip()
        meta = extract_ordinance_metadata(btxt)
        section.update({"body": btxt, **meta, "subsection_count": count_subsections(btxt)})
        ch_list.append(section)

    for idx, p in enumerate(paragraphs):
        if idx in typed_hits:
            if cur_c:
                close(cur_c)
                cur_b = []
            sn, stitle, inl = typed_hits[idx]
            cur_c = _book_node(sn, "section", "", stitle)
            if inl:
                cur_b.append(inl)
        elif cur_c is None:
            pre.append(p)
        else:
            cur_b.append(p)
    if cur_c:
        close(cur_c)
    return pre, ch_list


def split_section_body_into_children(
    body: str,
    parent_number: str = "",
    line_meta: dict | None = None,
) -> tuple[str, list[dict], str]:
    """Split a monolithic code section body into recursive child sections across common city formats."""
    raw = (body or "").strip()
    if not raw:
        return ("", [], "")
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw) if p.strip()]
    if len(paragraphs) < 2:
        return (raw, [], "")

    if best := _best_numbering_scheme(paragraphs, parent_number):
        return best

    # Typographic numbered sections (bold / larger-font '1. Heading' or '1 Heading') if no scheme matched
    if line_meta:
        typed_hits = _typographic_headings(paragraphs, parent_number, line_meta)
        if len(typed_hits) >= 2:
            pre, ch_list = _sections_at_headings(paragraphs, typed_hits)
            if len(ch_list) >= 2:
                return ("\n\n".join(pre).strip(), ch_list, "typographic_numbered")

    # Subdivision fallback (e.g. Subd. 1. Purpose., Subd. 2. Definitions.)
    preamble, children = _build_children_for_scheme(paragraphs, "subdivision", parent_number=parent_number)
    if len(children) >= 2:
        if parent_number:
            for c in children:
                sub_d = c["section_number"].replace("Subd. ", "").strip()
                c["section_number"] = f"{parent_number} Subd. {sub_d}"
        return (preamble, children, "subdivision")

    return (raw, [], "")


def _is_code_book(work: list[str], chapter_hits: int, dotted3_hits: int) -> bool:
    """True when the headings show a whole book rather than a single chapter or section."""
    if chapter_hits >= 2:
        return True
    article_hits = sum(1 for p in work if _ARTICLE_LINE_RE.match(p))
    prefixed_sec_hits = sum(1 for p in work if _PREFIXED_SEC_LINE_RE.match(p))
    if chapter_hits == 1 and (prefixed_sec_hits >= 2 or dotted3_hits >= 2 or article_hits >= 1):
        return True
    return prefixed_sec_hits >= 3 and sum(1 for p in work if re.match(r"^(?:Sec(?:tion)?\.?|§+)\s*\d+[-.]\d+", p, re.I)) >= 2


class _BookBuilder:
    """The chapter tree under construction, and where in it the next paragraph belongs."""

    def __init__(self, work: list[str], dotted3_hits: int) -> None:
        self.dotted3_hits = dotted3_hits
        self.chapters: list[dict] = []
        self.chap_by_prefix: dict[str, dict] = {}
        self.current_chapter: dict | None = None
        self.current_article_node: dict | None = None
        self.current_division_node: dict | None = None
        self.current_section: dict | None = None
        self.section_body_blocks: list[str] = []
        self.current_preamble: dict | None = None
        self.front_matter: list[str] = []
        self.empty_headings: list[str] = []
        self.loose_text: dict[int, tuple[dict, list[str]]] = {}
        self.seen_sec_nums_by_chap: dict[str, Counter[str]] = {}
        self.listed_numbers = {m.group(1).lower() for p in work if (m := self.section_heading(p))}

    def section_heading(self, p: str) -> re.Match | None:
        return _PREFIXED_SEC_LINE_RE.match(p) or (_DOTTED_3PART_LINE_RE.match(p) if self.dotted3_hits >= 2 else None)

    def is_only_heading(self, p: str) -> bool:
        """A contents entry repeats a heading found elsewhere; the only heading for a section is the section itself."""
        m = self.section_heading(p)
        return m is not None and m.group(1).lower() not in self.listed_numbers

    @property
    def chapter(self) -> dict:
        """The chapter being filled, for callers that run only after one was started."""
        if self.current_chapter is None:
            raise RuntimeError("No chapter has been started")
        return self.current_chapter

    def ensure_chapter(self, prefix: str, title: str = "") -> dict:
        norm_p = prefix.strip() or "General"
        if norm_p in self.chap_by_prefix:
            self.current_chapter = self.chap_by_prefix[norm_p]
            if title and not self.current_chapter["title"]:
                self.current_chapter["title"] = title
            return self.current_chapter
        ch = {
            "code_prefix": norm_p,
            "title": title or (f"Chapter {norm_p}" if not norm_p.startswith("Ch.") else norm_p.replace("Ch. ", "Chapter ")),
            "sections": [],
        }
        self.chapters.append(ch)
        self.chap_by_prefix[norm_p] = ch
        self.seen_sec_nums_by_chap[norm_p] = Counter()
        self.current_chapter = ch
        return ch

    def unique_num(self, chap: dict, num: str) -> str:
        c = self.seen_sec_nums_by_chap.setdefault(chap["code_prefix"], Counter())
        c[num.lower()] += 1
        return num if c[num.lower()] == 1 else f"{num}-{c[num.lower()]}"

    def flush_section(self) -> None:
        section = self.current_section
        if not section:
            self.section_body_blocks = []
            return
        body = "\n\n".join(self.section_body_blocks).strip()
        meta = extract_ordinance_metadata(body)
        section["body"] = body
        section["ordinance_ref"] = meta["ordinance_ref"]
        section["effective_date"] = meta["effective_date"]
        section["subsection_count"] = count_subsections(body)
        target_parent = self.current_division_node or self.current_article_node
        if target_parent is not None:
            target_parent["children"].append(section)
        else:
            self.chapter["sections"].append(section)
        self.current_section = None
        self.section_body_blocks = []

    def keep_loose_text(self, p: str) -> None:
        container = self.current_division_node or self.current_article_node
        if container is None:
            if self.current_chapter is None:
                self.front_matter.append(p)
                return
            if self.current_preamble is None:
                self.current_preamble = _book_node(self.unique_num(self.current_chapter, "Preamble"), "section", "", "Preamble")
                self.current_chapter["sections"].append(self.current_preamble)
            container = self.current_preamble
        self.loose_text.setdefault(id(container), (container, []))[1].append(p)

    def add_text(self, p: str) -> None:
        if self.current_section is not None:
            self.section_body_blocks.append(p)
        else:
            self.keep_loose_text(p)

    def add_paragraph(self, p: str) -> None:
        if _is_toc_block(p) and not self.is_only_heading(p):
            # Leader dots inside a section are usually a fee or rate schedule, not a contents list
            if self.current_section is not None:
                self.section_body_blocks.append(p)
            return
        if cm := _CHAPTER_LINE_RE.match(p):
            self.start_chapter(cm)
        elif am := _ARTICLE_LINE_RE.match(p):
            self.start_article_or_division(am)
        elif sm := self.section_heading(p):
            self.start_section(p, sm)
        else:
            self.add_text(p)

    def start_chapter(self, cm: re.Match) -> None:
        self.flush_section()
        self.current_article_node = None
        self.current_division_node = None
        self.current_preamble = None
        ch_id = cm.group(1).strip()
        ch_title = smart_title((cm.group(2) or "").lstrip("-–—.: ")) or f"Chapter {ch_id}"
        self.ensure_chapter(f"Ch. {ch_id}", ch_title)

    def start_article_or_division(self, am: re.Match) -> None:
        self.flush_section()
        if self.current_chapter is None:
            self.ensure_chapter("General", "General Provisions")
        kind_kw = am.group(1).upper()
        art_id = am.group(2).strip()
        art_name = smart_title((am.group(3) or "").lstrip("-–—.: "))
        if kind_kw in ("ARTICLE", "PART"):
            self.start_article(kind_kw, art_id, art_name)
        else:  # DIVISION
            self.start_division(art_id, art_name)

    def start_article(self, kind_kw: str, art_id: str, art_name: str) -> None:
        self.current_division_node = None
        short_kw = "Art." if kind_kw == "ARTICLE" else "Part"
        num = self.unique_num(self.chapter, f"{short_kw} {art_id}")
        label = f"{kind_kw.title()} {art_id} — {art_name}" if art_name else f"{kind_kw.title()} {art_id}"
        self.current_article_node = _book_node(num, "article", label, art_name or f"{kind_kw.title()} {art_id}")
        self.chapter["sections"].append(self.current_article_node)

    def start_division(self, art_id: str, art_name: str) -> None:
        article = self.current_article_node
        parent_prefix = f"{article['section_number']} / " if article else ""
        num = self.unique_num(self.chapter, f"{parent_prefix}Div. {art_id}")
        label = f"Division {art_id} — {art_name}" if art_name else f"Division {art_id}"
        self.current_division_node = _book_node(
            num, "division", article["article"] if article else label, art_name or f"Division {art_id}"
        )
        if article is not None:
            article["children"].append(self.current_division_node)
        else:
            self.chapter["sections"].append(self.current_division_node)

    def start_section(self, p: str, sm: re.Match) -> None:
        sec_num = sm.group(1).strip()
        sec_rest = (sm.group(2) or "").strip() if len(sm.groups()) >= 2 else ""
        if sec_rest and sec_rest[0].islower():
            # A sentence that only mentions a section, not a heading.
            self.add_text(p)
            return
        self.flush_section()
        sec_title, inline_body = _split_heading_and_body(sec_rest)
        sec_title = sec_title or f"Section {sec_num}"
        if self.current_chapter is None:
            inferred_pref = chapter_prefix_for_section(sec_num)
            self.ensure_chapter(inferred_pref, f"Chapter {inferred_pref.replace('Ch. ', '')}")
        art_label = (
            self.current_division_node["article"]
            if self.current_division_node
            else (self.current_article_node["article"] if self.current_article_node else "")
        )
        self.current_section = _book_node(self.unique_num(self.chapter, sec_num), "section", art_label, sec_title)
        if inline_body:
            self.section_body_blocks.append(inline_body)

    def _prune_empty_containers(self, nodes: list[dict]) -> list[dict]:
        kept: list[dict] = []
        for n in nodes:
            if n.get("children"):
                n["children"] = self._prune_empty_containers(n["children"])
            if n.get("node_type") in ("article", "division") and not n.get("children") and not n.get("body"):
                self.empty_headings.append(n["title"])
                continue
            kept.append(n)
        return kept

    def finish(self) -> list[dict]:
        """Attach the loose text and drop headings that ended up empty."""
        self.flush_section()
        for container, blocks in self.loose_text.values():
            container["body"] = "\n\n".join(blocks).strip()
            container.update(extract_ordinance_metadata(container["body"]))
            container["subsection_count"] = count_subsections(container["body"])
        for ch in self.chapters:
            ch["sections"] = self._prune_empty_containers(ch["sections"])
            if not ch["sections"]:
                self.empty_headings.append(ch["title"])
        return [ch for ch in self.chapters if ch["sections"]]


def _left_out_warnings(filename: str, front_matter: list[str], empty_headings: list[str]) -> list[str]:
    label = filename or "PDF"
    warnings: list[str] = []
    if front_matter:
        excerpt = front_matter[0] if len(front_matter[0]) <= 120 else f"{front_matter[0][:120]}…"
        warnings.append(
            f"{label}: {len(front_matter)} paragraph(s) before the first chapter were not imported, "
            f'starting with "{excerpt}". Add them by hand if they are part of the code.'
        )
    if empty_headings:
        names = "; ".join(empty_headings[:10]) + ("; …" if len(empty_headings) > 10 else "")
        warnings.append(f"{label}: headings with no text under them were left out: {names}")
    return warnings


def _detect_multi_section_book(
    paragraphs: list[str],
    filename: str = "",
    warnings: list[str] | None = None,
) -> list[dict] | None:
    """Split a full Municipal Code book into Chapters -> optional Article/Division -> Sections.

    Text under an article or division heading is kept as that container's body, and text directly
    under a chapter heading becomes a "Preamble" section. Anything left out is named in ``warnings``.
    """
    warnings = warnings if warnings is not None else []
    work = _strip_toc_blocks(paragraphs)
    chapter_hits = sum(1 for p in work if _CHAPTER_LINE_RE.match(p))
    dotted3_hits = sum(1 for p in work if _DOTTED_3PART_LINE_RE.match(p))
    fn_info = infer_section_info_from_filename(filename)

    if fn_info.get("section_number") and chapter_hits < 2:
        return None
    if not _is_code_book(work, chapter_hits, dotted3_hits):
        return None

    book = _BookBuilder(work, dotted3_hits)
    for p in paragraphs:
        book.add_paragraph(p)
    chapters = book.finish()
    warnings.extend(_left_out_warnings(filename, book.front_matter, book.empty_headings))
    return chapters or None


def _placeholder_section_number(raw_bytes: bytes) -> str:
    """Number for a PDF that shows none: distinct per document, and the same when that document is re-imported."""
    return f"Unnumbered {hashlib.sha256(raw_bytes).hexdigest()[:8]}"


def parse_code_pdf(  # noqa: C901, PLR0912, PLR0915
    raw_bytes: bytes,
    filename: str = "",
    split_children: bool = True,
    enable_ocr: bool = True,
) -> dict:
    """Parse a PDF (single section OR multi-chapter Code book) into a recursive chapters & sections tree."""
    doc_info = extract_pdf_document(raw_bytes, enable_ocr=enable_ocr)
    pages_text = doc_info["pages_text"]
    label = filename or "PDF"
    warnings: list[str] = [f"{label}: {w}" for w in doc_info["warnings"]]
    unread_pages = list(doc_info.get("unread_pages") or [])
    no_number_warning = f"{label}: no section number was found, so a placeholder number was assigned. Please set the correct number."

    if not any(p.strip() for p in pages_text):
        warnings.append(f"{filename or 'PDF'}: no selectable text extracted (scanned image PDF — enable OCR or view original PDF).")
        info = infer_section_info_from_filename(filename)
        if not info["section_number"]:
            warnings.append(no_number_warning)
        return {
            "kind": "section",
            "pages": doc_info["page_count"],
            "used_ocr": doc_info["used_ocr"],
            "ocr_pages": doc_info["ocr_pages"],
            "ocr_reason": doc_info["ocr_reason"],
            "unread_pages": unread_pages,
            "pages_text": pages_text,
            "detected_scheme": "",
            "chapters": [
                {
                    "code_prefix": info["chapter_prefix"],
                    "title": info["chapter_title"] or f"Chapter {info['chapter_prefix']}",
                    "sections": [
                        {
                            "section_number": info["section_number"] or _placeholder_section_number(raw_bytes),
                            "node_type": "section",
                            "article": "",
                            "title": info["title"] or "Untitled Section",
                            "summary": "",
                            "body": "",
                            "ordinance_ref": "",
                            "effective_date": "",
                            "subsection_count": 0,
                            "children": [],
                        }
                    ],
                }
            ],
            "warnings": warnings,
        }

    cleaned = clean_pdf_pages(pages_text)
    paragraphs = [p for p in cleaned.split("\n\n") if p.strip()]

    book_chapters = _detect_multi_section_book(paragraphs, filename=filename, warnings=warnings)
    if book_chapters:
        return {
            "kind": "book",
            "pages": doc_info["page_count"],
            "used_ocr": doc_info["used_ocr"],
            "ocr_pages": doc_info["ocr_pages"],
            "ocr_reason": doc_info["ocr_reason"],
            "unread_pages": unread_pages,
            "pages_text": pages_text,
            "detected_scheme": "book",
            "chapters": book_chapters,
            "warnings": warnings,
        }

    # Single-section / single-series PDF
    info = infer_section_info_from_filename(filename)
    sec_num = info["section_number"]
    sec_title = info["title"]
    article = ""

    if paragraphs:
        cm = _CHAPTER_LINE_RE.match(paragraphs[0])
        if cm:
            if not sec_num:
                sec_num = cm.group(1).strip()
            if not sec_title:
                sec_title = smart_title(cm.group(2) or "")
            paragraphs = paragraphs[1:]
        else:
            top = _TOP_SEC_TITLE_RE.match(paragraphs[0])
            if top:
                if not sec_num:
                    sec_num = top.group(1).strip()
                if not sec_title:
                    sec_title = smart_title(top.group(2))
                paragraphs = paragraphs[1:]
            else:
                ms = _PREFIXED_SEC_LINE_RE.match(paragraphs[0])
                if ms and not sec_num:
                    sec_num = ms.group(1).strip()
                    if not sec_title:
                        sec_title = smart_title(ms.group(2).rstrip("."))
                    paragraphs = paragraphs[1:]

    if paragraphs and (am := _ARTICLE_LINE_RE.match(paragraphs[0])):
        art_name = smart_title(am.group(3) or "")
        article = f"{am.group(1).title()} {am.group(2).strip()} — {art_name}" if art_name else f"{am.group(1).title()} {am.group(2).strip()}"

    body = "\n\n".join(paragraphs).strip()
    if not sec_num:
        sec_num = _placeholder_section_number(raw_bytes)
        sec_title = sec_title or "Untitled Section"
        warnings.append(no_number_warning)
    sec_title = sec_title or f"Section {sec_num}"
    ch_prefix = info["chapter_prefix"] if info["chapter_prefix"] != "General" else chapter_prefix_for_section(sec_num)

    children: list[dict] = []
    detected_scheme = ""
    node_type = "section"
    parent_body = body

    if split_children and body:
        preamble, split_kids, scheme = split_section_body_into_children(
            body,
            parent_number=sec_num,
            line_meta=doc_info.get("line_styles"),
        )
        if len(split_kids) >= 2:
            parent_body = preamble
            children = split_kids
            detected_scheme = scheme
            node_type = "series"

    meta = extract_ordinance_metadata(body, filename)
    if children:
        child_ords = [c["ordinance_ref"] for c in children if c.get("ordinance_ref")]
        child_effs = [c["effective_date"] for c in children if c.get("effective_date")]
        if not meta["ordinance_ref"] and child_ords:
            meta["ordinance_ref"] = child_ords[-1]
        if not meta["effective_date"] and child_effs:
            meta["effective_date"] = child_effs[-1]

    return {
        "kind": "section",
        "pages": doc_info["page_count"],
        "used_ocr": doc_info["used_ocr"],
        "ocr_pages": doc_info["ocr_pages"],
        "ocr_reason": doc_info["ocr_reason"],
        "unread_pages": unread_pages,
        "pages_text": pages_text,
        "detected_scheme": detected_scheme,
        "chapters": [
            {
                "code_prefix": ch_prefix,
                "title": info["chapter_title"] or f"Chapter {ch_prefix}",
                "sections": [
                    {
                        "section_number": sec_num,
                        "node_type": node_type,
                        "article": article,
                        "title": sec_title,
                        "summary": "",
                        "body": parent_body,
                        "ordinance_ref": meta["ordinance_ref"],
                        "effective_date": meta["effective_date"],
                        "subsection_count": len(children) if children else count_subsections(parent_body),
                        "children": children,
                    }
                ],
            }
        ],
        "warnings": warnings,
    }
