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

"""The web app's source files, whether they are JavaScript or TypeScript."""

from __future__ import annotations

from pathlib import Path

from tests.support.paths import REPO

WEB_SRC = REPO / "web" / "src"
MARKUP = (".jsx", ".tsx")
SOURCE = (".js", ".ts", *MARKUP)


def source_files(folder: Path = WEB_SRC, suffixes: tuple[str, ...] = SOURCE) -> list[Path]:
    """Every source file under ``folder``, tests included. Not the types that ``npm run types`` makes."""
    return sorted(
        path for path in folder.rglob("*") if path.suffix in suffixes and path.is_file() and "apiTypes" not in path.parts
    )


def source_file(name: str) -> Path:
    """The file for ``name``, such as ``core/theme``, whichever language it is in now."""
    found = [path for suffix in SOURCE if (path := WEB_SRC / f"{name}{suffix}").is_file()]
    assert len(found) == 1, f"web/src/{name}: expected one source file, found {found}"
    return found[0]
