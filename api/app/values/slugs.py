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

"""The one way a title or a typed address becomes part of a web address.

Addresses already saved are never rebuilt with this: they are looked up as stored.
web/src/core/reservePaths.js follows the same rules.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

# Letters that Unicode decomposition leaves whole.
_LETTERS = str.maketrans({
    "ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d",
    "ð": "d", "þ": "th", "ħ": "h", "ŧ": "t", "ı": "i",
})


def _plain(text: str) -> str:
    """Lowercase, without accents."""
    folded = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", text).lower())
    return "".join(c for c in folded if unicodedata.category(c) != "Mn").translate(_LETTERS)


def slugify(text: str | None, fallback: str = "", max_len: int = 80, *, tag_lost: bool = True) -> str:
    """Lowercase letters, digits and single hyphens, at most max_len long.

    Letters or digits with no plain Latin form (Cyrillic, Chinese, ...) cannot appear in
    the result. So that such titles do not all get one address, a short code made from the
    whole text is then added. tag_lost=False leaves it off, for addresses that carry an ID.
    """
    plain = _plain(text or "")
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:max_len].rstrip("-")
    if not (tag_lost and any(c.isalnum() and not c.isascii() for c in plain)):
        return slug or fallback
    code = hashlib.sha256(" ".join(plain.split()).encode()).hexdigest()[:6]
    head = (slug or fallback)[: max(0, max_len - len(code) - 1)].rstrip("-")
    return f"{head}-{code}" if head else code


def is_id(key: str) -> bool:
    """Whether part of an address is a number and not a slug. ``isdigit()`` alone also accepts ``²``, which ``int()`` cannot read."""
    return key.isascii() and key.isdigit()
