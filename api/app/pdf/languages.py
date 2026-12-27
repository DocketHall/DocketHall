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

"""What counts as the language of a document. Only a real language tells a screen reader how to pronounce it.

Like every file that check_worker.py loads, this must not import the application.
"""
import re

# The two-letter codes of ISO 639-1.
_LANGUAGES = (
    " aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz ee el en eo es et "
    "eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl "
    "km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj "
    "om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to "
    "tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu "
)
_TAG_RE = re.compile(r"([a-z]{2,3})(-[a-z0-9]{2,8})*", re.IGNORECASE)


def is_language_tag(text: str) -> bool:
    """Whether this is a tag such as "en-US" or "hmn". A code of three letters is taken as it is."""
    match = _TAG_RE.fullmatch(text)
    return match is not None and (len(match[1]) == 3 or f" {match[1].lower()} " in _LANGUAGES)


def optional_language(text: str) -> str:
    """The tag, trimmed, with "es_MX" as "es-MX". "" is accepted."""
    tag = text.strip().replace("_", "-")
    if tag and not is_language_tag(tag):
        raise ValueError("Enter a language code, such as en-US or es")
    return tag
