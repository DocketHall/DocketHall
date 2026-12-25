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

"""Splitting the text of one long section into the sections numbered inside it."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
import re

from .book_node import book_node
from .first_heading import split_heading_and_body
from .ocr_and_clean import (
    _CAPS_INLINE_HEAD_RE,
    _CAPS_ONLY_HEAD_RE,
    _DOTTED_3PART_LINE_RE,
    _DOTTED_SERIES_LINE_RE,
    _HYPHEN_SEC_LINE_RE,
    _PREFIXED_SEC_LINE_RE,
    _PUNCT_HEAD_RE,
    _SUBD_RE,
    count_subsections,
    extract_ordinance_metadata,
)


def _number_and_rest(pattern: re.Pattern, block: str) -> tuple[str, str] | None:
    m = pattern.match(block)
    return (m.group(1).strip(), (m.group(2) or "").strip()) if m else None


def _titled(num: str, rest: str) -> tuple[str, str, str] | None:
    title, inline = split_heading_and_body(rest)
    return (num, title, inline) if title else None


def _dotted_3part_heading(b: str) -> tuple[str, str, str] | None:
    hit = _number_and_rest(_DOTTED_3PART_LINE_RE, b)
    if not hit:
        return None
    num, rest = hit
    if not rest or rest[0].islower():
        return None
    return _titled(num, rest)


def _dotted_series_heading(b: str) -> tuple[str, str, str] | None:
    hit = _number_and_rest(_DOTTED_SERIES_LINE_RE, b)
    if not hit:
        return None
    num, rest = hit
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
    return _titled(num, rest)


def _prefixed_heading(b: str) -> tuple[str, str, str] | None:
    hit = _number_and_rest(_PREFIXED_SEC_LINE_RE, b)
    if not hit:
        return None
    num, rest = hit
    if not rest:
        return (num, f"Section {num}", "")
    if rest[0].islower():
        return None
    title, inline = split_heading_and_body(rest)
    return (num, title or f"Section {num}", inline)


def _hyphen_heading(b: str) -> tuple[str, str, str] | None:
    hit = _number_and_rest(_HYPHEN_SEC_LINE_RE, b)
    return _titled(*hit) if hit else None


def _subdivision_heading(b: str) -> tuple[str, str, str] | None:
    hit = _number_and_rest(_SUBD_RE, b)
    if not hit:
        return None
    sub_n, rest = hit
    if not rest or rest[0].islower():
        return None
    if not (_PUNCT_HEAD_RE.match(rest) or _CAPS_ONLY_HEAD_RE.match(rest) or _CAPS_INLINE_HEAD_RE.match(rest)):
        return None
    title, inline = split_heading_and_body(rest)
    return (f"Subd. {sub_n}", title or f"Subdivision {sub_n}", inline)


_SCHEME_HEADINGS: dict[str, Callable[[str], tuple[str, str, str] | None]] = {
    "dotted_3part": _dotted_3part_heading,
    "dotted_series": _dotted_series_heading,
    "prefixed_sec": _prefixed_heading,
    "hyphen_sec": _hyphen_heading,
    "subdivision": _subdivision_heading,
}


def _match_heading_for_scheme(block: str, scheme: str) -> tuple[str, str, str] | None:
    """Try matching a block as a child heading under a specific numbering scheme."""
    b = block.strip()
    matcher = _SCHEME_HEADINGS.get(scheme)
    return matcher(b) if b and matcher else None


def _number_prefix(number: str) -> str:
    return re.split(r"[.-]", number, maxsplit=1)[0].upper()


def _under_dominant_prefix(
    candidates: list[tuple[int, str, str, str]], scheme: str, parent_number: str
) -> list[tuple[int, str, str, str]]:
    """Drop stray numbers, such as decimals, that are not numbered like the parent or like most of the others."""
    pref_counts = Counter(_number_prefix(num) for _, num, _, _ in candidates)
    clean_parent = (parent_number or "").strip().upper()
    dom_pref = ""
    if clean_parent and pref_counts.get(clean_parent, 0) >= 2:
        dom_pref = clean_parent
    elif pref_counts and scheme == "dotted_series":
        top_pref, top_cnt = pref_counts.most_common(1)[0]
        if top_cnt >= 2 and top_cnt >= max(2, len(candidates) // 2):
            dom_pref = top_pref
    if not dom_pref:
        return candidates
    return [c for c in candidates if _number_prefix(c[1]) == dom_pref]


def _build_children_for_scheme(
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
        candidates = _under_dominant_prefix(candidates, scheme, parent_number)

    seen_nums: Counter[str] = Counter()
    hits: dict[int, tuple[str, str, str]] = {}
    for idx, num, title, inline in candidates:
        seen_nums[num.lower()] += 1
        uniq_num = num if seen_nums[num.lower()] == 1 else f"{num}-{seen_nums[num.lower()]}"
        hits[idx] = (uniq_num, title, inline)
    preamble, children = _sections_at_headings(paragraphs, hits)
    return ("\n\n".join(preamble).strip(), children)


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
            title, inline = split_heading_and_body(m.group(2))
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
            cur_c = book_node(sn, "section", "", stitle)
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
