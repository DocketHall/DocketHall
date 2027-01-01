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

"""Reading a whole code book: chapters, then articles and divisions, then sections."""
from __future__ import annotations

from collections import Counter
import re

from .book_node import book_node
from .first_heading import split_heading_and_body
from .ocr_and_clean import (
    _ARTICLE_LINE_RE,
    _CHAPTER_LINE_RE,
    _DOTTED_3PART_LINE_RE,
    _PREFIXED_SEC_LINE_RE,
    _TOC_DOTS_RE,
    chapter_prefix_for_section,
    count_subsections,
    extract_ordinance_metadata,
    infer_section_info_from_filename,
    smart_title,
)
from ....text.words import counted


def _is_toc_block(paragraph: str) -> bool:
    return len(paragraph) < 220 and bool(_TOC_DOTS_RE.search(paragraph))


def _strip_toc_blocks(paragraphs: list[str]) -> list[str]:
    return [p for p in paragraphs if not _is_toc_block(p)]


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
                self.current_preamble = book_node(self.unique_num(self.current_chapter, "Preamble"), "section", "", "Preamble")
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
        self.current_article_node = book_node(num, "article", label, art_name or f"{kind_kw.title()} {art_id}")
        self.chapter["sections"].append(self.current_article_node)

    def start_division(self, art_id: str, art_name: str) -> None:
        article = self.current_article_node
        parent_prefix = f"{article['section_number']} / " if article else ""
        num = self.unique_num(self.chapter, f"{parent_prefix}Div. {art_id}")
        label = f"Division {art_id} — {art_name}" if art_name else f"Division {art_id}"
        self.current_division_node = book_node(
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
        sec_title, inline_body = split_heading_and_body(sec_rest)
        sec_title = sec_title or f"Section {sec_num}"
        if self.current_chapter is None:
            inferred_pref = chapter_prefix_for_section(sec_num)
            self.ensure_chapter(inferred_pref, f"Chapter {inferred_pref.replace('Ch. ', '')}")
        art_label = (
            self.current_division_node["article"]
            if self.current_division_node
            else (self.current_article_node["article"] if self.current_article_node else "")
        )
        self.current_section = book_node(self.unique_num(self.chapter, sec_num), "section", art_label, sec_title)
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
            f"{label}: {counted(len(front_matter), 'paragraph')} before the first chapter not imported, "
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
