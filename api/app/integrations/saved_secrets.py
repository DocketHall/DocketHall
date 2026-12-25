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

"""Keys and passwords that are saved: how they are shown, and when they must be typed again."""
from fastapi import HTTPException


def mask_key(key: str) -> str:
    """Enough of a long key to tell which one is saved. A shorter one could be guessed from its ends."""
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) < 20:
        return "••••••••"
    return f"{k[:4]}••••••••{k[-4:]}"


def require_new_secret(cur_secret: str, new_secret_given: bool, before: tuple, after: tuple, detail: str) -> None:
    """A stored secret stays with the server it was entered for: moving it elsewhere needs it typed again."""
    if cur_secret.strip() and not new_secret_given and before != after:
        raise HTTPException(status_code=400, detail=detail)
