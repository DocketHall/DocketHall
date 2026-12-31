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

"""Saved keys, passwords and secrets of outside services: when one must be typed again, and the question before one is lost.

A question never shows any part of one.
"""

from fastapi import HTTPException

from ..saving.ask_first import ask_first


def _listed(names: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def ask_to_replace_secrets(*secrets: tuple[str, str, str], also: str = "") -> None:
    """Ask before a saved secret is lost, because nobody can read the old one here to put it back.

    Each is what it is called, the saved one and the next one, not encrypted. `also` is what else the change means.
    Call this last, after every check that can refuse the change.
    """
    replaced = [name for name, old, new in secrets if old.strip() and new.strip() and old != new]
    removed = [name for name, old, new in secrets if old.strip() and not new.strip()]
    if not replaced and not removed:
        return
    parts = [f"{verb} the saved {_listed(names)}" for verb, names in (("replace", replaced), ("remove", removed)) if names]
    title = " and ".join(parts)
    ask_first(
        "replace_secret", f"{title[0].upper()}{title[1:]}?", button="Replace" if replaced else "Remove", danger=True,
        because=["DocketHall cannot show what is saved now, so to use it again you need your own copy.", also],
    )


def require_new_secret(cur_secret: str, new_secret_given: bool, before: tuple, after: tuple, detail: str) -> None:
    """A stored secret stays with the server it was entered for: moving it elsewhere needs it typed again."""
    if cur_secret.strip() and not new_secret_given and before != after:
        raise HTTPException(status_code=400, detail=detail)
