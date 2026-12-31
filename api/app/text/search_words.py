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

"""Matching and ordering for the public search: everyday synonyms, word by word matching, and which hit comes first."""
from __future__ import annotations

import re

# Words residents use for the same city service. A search for one also looks for the others.
SYNONYMS: tuple[tuple[str, ...], ...] = (
    ("trash", "garbage", "rubbish", "refuse"),
    ("recycling", "recycle"),
    ("job", "employment", "career"),
    ("citation", "ticket"),
    ("sidewalk", "walkway"),
)
_MOST_SEARCHES = 6

# Where a hit stands among hits that match equally well. A module says where its own stand (``PublicSite.search_tier``).
SERVICE, INFORMATION, ORDINARY, REFERENCE, RECORD = range(5)


def variants(term: str) -> list[str]:
    """The search as typed, then with each word that has synonyms swapped for them."""
    typed = " ".join(term.lower().split())
    padded = f" {typed} "
    found = [typed]
    for group in SYNONYMS:
        for word in group:
            for said in (word, f"{word}s"):
                if f" {said} " in padded:
                    found += [padded.replace(f" {said} ", f" {other} ").strip() for other in group if other != word]
    return list(dict.fromkeys(found))[:_MOST_SEARCHES]


def has_every_word(text: str, words: str) -> bool:
    """Whether each word of ``words`` is in ``text``, in any order. A plural also finds the singular."""
    low = text.lower()
    return all(word in low or (len(word) > 3 and word.endswith("s") and word[:-1] in low) for word in words.lower().split())


def containing(text: str) -> str:
    """For ``LIKE`` and ``ILIKE``: a pattern for what has ``text`` in it. A typed % or _ stands for itself."""
    return f"%{re.sub(r'([%_\\])', r'\\\1', text)}%"


def each_word(typed: str) -> list[str]:
    """For ``concat_ws(' ', <columns>) ILIKE ALL(%s)``, which every search uses: each typed word is in one of the columns.

    A plural also finds the singular. With nothing typed, everything matches.
    """
    return [containing(word[:-1] if len(word) > 3 and word.lower().endswith("s") else word) for word in typed.split()]


def relevance(hit: dict, searches: list[str]) -> int:
    """How well a hit matches: the words together in its title, then all in its title, then all in what is shown of it."""
    title = str(hit.get("title") or "")
    shown = f"{title} {hit.get('subtitle') or ''}"
    best = 0
    for words in searches:
        if words in title.lower():
            return 3
        if has_every_word(title, words):
            best = 2
        elif has_every_word(shown, words):
            best = max(best, 1)
    return best


def title_words(hit: dict, searches: list[str]) -> int:
    """How many of the searched words are in the title of a hit."""
    title = str(hit.get("title") or "")
    return max((sum(has_every_word(title, word) for word in words.split()) for words in searches), default=0)


def ranked(hits: list[dict], searches: list[str]) -> list[dict]:
    """Best match first; then services before reference and records; then more of the words in the title.
    Otherwise the order they were found in."""
    return sorted(
        hits,
        key=lambda hit: (-relevance(hit, searches), hit.get("tier", ORDINARY), -title_words(hit, searches)),
    )


def identity(hit: dict) -> tuple:
    """What tells two hits apart, so that one found by two synonyms is listed once."""
    key = hit.get("id")
    if key is None:
        key = (hit.get("title"), hit.get("subtitle"), hit.get("slug"), hit.get("href"))
    return (hit["module_id"], key)
