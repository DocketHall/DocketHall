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

"""Names shown to the public beside comments and speaker sign-ups."""
import re
import unicodedata
from collections.abc import Iterable

from ..auth.roles import CITY_ROLES
from ..values.field_errors import field_error
from ..registry import get_all_registered_modules
from ..db.rows import Conn

ANONYMOUS_NAME = "Resident"
STAFF_BYLINE = "City Staff"
MAX_PUBLIC_NAME = 80

_HONORIFICS = {"mr", "mrs", "ms", "miss", "mx", "dr"}
# Words that claim an official position wherever they appear in a name.
_OFFICIAL_WORDS = {
    "admin", "administrator", "alderman", "alderperson", "alderwoman", "city", "council", "councillor",
    "councilman", "councilmember", "councilor", "councilperson", "councilwoman", "department", "dept",
    "dockethall", "enforcement", "fire", "government", "moderator", "municipal", "office", "official", "police", "staff",
}
# Titles that are also surnames, so they only count at the start of a name or after a comma or dash.
_LEADING_TITLES = {
    "attorney", "chief", "clerk", "commissioner", "deputy", "hon", "honorable", "judge", "manager", "mayor",
    "sheriff", "treasurer", "vice",
}
# Words that may stand before such a title, as in "The Mayor" or "Acting Clerk".
_BEFORE_TITLES = {"acting", "assistant", "interim", "our", "the", "your"}


def public_author_name(name: str | None) -> str:
    """Return a name that is safe to publish: an email address is never shown, even on older rows."""
    clean = " ".join((name or "").split())
    if not clean or "@" in unicodedata.normalize("NFKC", clean):
        return ANONYMOUS_NAME
    return clean


def staff_name(conn: Conn, user_id: int) -> str:
    """What a message from a staff member calls them: their name, never the name they sign in with."""
    row = conn.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,)).fetchone()
    name = f"{row['first_name']} {row['last_name']}" if row else ""
    return STAFF_BYLINE if public_author_name(name) == ANONYMOUS_NAME else public_author_name(name)


def names_for_public(conn: Conn, usernames: Iterable[str]) -> dict[str, str]:
    """What to call these accounts when somebody outside the city reads it, by sign-in name in lower case.

    A name that belongs to no account any more is left out.
    """
    asked = sorted({name.strip().lower() for name in usernames} - {""})
    if not asked:
        return {}
    rows = conn.execute(
        "SELECT LOWER(username) AS username, role, first_name, last_name, jsonb_array_length(permissions) > 0 AS has_grants "
        "FROM users WHERE LOWER(username) = ANY(%s)", (asked,),
    ).fetchall()
    names = {}
    for row in rows:
        name = public_author_name(f"{row['first_name'] or ''} {row['last_name'] or ''}")
        works_here = row["role"] in CITY_ROLES or row["has_grants"]
        names[row["username"]] = STAFF_BYLINE if works_here and name == ANONYMOUS_NAME else name
    return names


def public_byline(author_name: str | None, created_by: str | None) -> str:
    """Who a post is by. Posts saved without a byline kept the writer's sign-in name, which is not published."""
    clean = " ".join((author_name or "").split())
    if clean.casefold() == (created_by or "").strip().casefold() or public_author_name(clean) != clean:
        return STAFF_BYLINE
    return clean


def _tokens(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text or "").casefold()
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    folded = re.sub(r"['’.]", "", folded)
    return re.findall(r"\w+", folded.replace("_", " "))


def _name_key(text: str) -> tuple[str, ...]:
    """Compare names regardless of case, accents, punctuation, honorifics and word order."""
    return tuple(sorted(t for t in _tokens(text) if t not in _HONORIFICS))


def _without_titles(text: str) -> tuple[str, ...]:
    """The key of the name inside "Jane Smith Mayor". Empty when only one name is left: "John Judge" is not "john"."""
    key = tuple(t for t in _name_key(text) if t not in _LEADING_TITLES)
    return key if len(key) > 1 else ()


def _claims_office(name: str) -> bool:
    words = set(_tokens(name))
    if words & _OFFICIAL_WORDS or {"public", "works"} <= words:
        return True
    for part in re.split(r"[,/|:()\-–—]", name):
        first = next((t for t in _tokens(part) if t not in _HONORIFICS and t not in _BEFORE_TITLES), "")
        if first in _LEADING_TITLES:
            return True
    return False


def _mixes_alphabets(name: str) -> bool:
    scripts = {unicodedata.name(ch, "").split(" ")[0] for ch in name if ch.isalpha()}
    return len(scripts & {"LATIN", "CYRILLIC", "GREEK"}) > 1


def _belongs_to_official(conn: Conn, name: str, user_id: int | None) -> bool:
    """Whether the name is that of another staff account or a listed city official."""
    key = _name_key(name)
    if not key:
        return False
    names: list[str] = []
    for db_row in conn.execute(
        "SELECT username, COALESCE(first_name, '') AS first_name, COALESCE(last_name, '') AS last_name FROM users "
        "WHERE is_active AND id IS DISTINCT FROM %s "
        "AND (role = ANY(%s) OR jsonb_array_length(permissions) > 0)",
        (user_id, sorted(CITY_ROLES)),
    ).fetchall():
        username, first, last = db_row["username"], db_row["first_name"], db_row["last_name"]
        names.append(username)
        if first.strip() and last.strip():
            names.append(f"{first} {last}")
    for module in get_all_registered_modules():
        if module.public.official_names:
            names.extend(module.public.official_names(conn))
    keys = {key, _without_titles(name)} - {()}
    return any(_name_key(n) in keys for n in names)


def _default_display_name(conn: Conn, user: dict, user_id: int | None, is_staff: bool) -> str:
    """The account's own name, when a comment may carry it."""
    own_name = " ".join(f"{user.get('first_name') or ''} {user.get('last_name') or ''}".split())
    for candidate in (own_name, user.get("username") or ""):
        name = public_author_name(candidate)
        if name == ANONYMOUS_NAME:
            continue
        if (is_staff or not _claims_office(name)) and not _belongs_to_official(conn, name, user_id):
            return name[:MAX_PUBLIC_NAME]
    return ANONYMOUS_NAME


def _require_name_shape(typed: str) -> None:
    if "@" in typed:
        raise ValueError("Please enter your name, not an email address. This name is shown publicly.")
    if len(typed) > MAX_PUBLIC_NAME:
        raise ValueError(f"Please enter a name of {MAX_PUBLIC_NAME} characters or fewer.")
    if (
        not any(ch.isalpha() for ch in typed)
        or not all(ch.isalpha() or unicodedata.category(ch).startswith("M") or ch in " .,'’-–" for ch in typed)
        or _mixes_alphabets(typed)
    ):
        raise ValueError("Please enter a name using letters, spaces, periods, commas, hyphens and apostrophes only.")


def comment_display_name(conn: Conn, user: dict, requested: str, field: str) -> str:
    """Choose the public name for a signed-in commenter. `field` is where the form asks for it, for a refusal.

    The comment stays tied to the account; this only decides what the public page shows.
    """
    try:
        return _display_name(conn, user, requested)
    except ValueError as exc:
        raise field_error(str(exc), field) from exc


def _display_name(conn: Conn, user: dict, requested: str) -> str:
    user_id = user.get("id") or None
    is_staff = user.get("role") in CITY_ROLES
    typed = " ".join(unicodedata.normalize("NFKC", requested or "").split())
    if not typed:
        return _default_display_name(conn, user, user_id, is_staff)
    _require_name_shape(typed)
    if _claims_office(typed) and not is_staff:
        raise ValueError("Please enter your own name without an official title or city department.")
    if is_staff and typed == user.get("username"):
        return typed
    if _belongs_to_official(conn, typed, user_id):
        raise ValueError(
            "That name matches a city official or staff member. If it is also your name, add a middle name or initial."
        )
    return typed
