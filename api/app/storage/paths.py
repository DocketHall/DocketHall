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

"""Object names and bucket names that are safe to use."""



DEFAULT_BUCKET = "records"


def _validate_safe_object_path(raw: str, *, allow_empty: bool = False) -> str:
    s = raw or ""
    if any(ord(c) < 32 for c in s) or "\\" in s:
        raise ValueError(f"Unsafe storage path: {raw!r}")
    clean = s.lstrip("/")
    if not clean:
        if allow_empty:
            return ""
        raise ValueError("object_name is required")
    if any(part == ".." for part in clean.split("/")):
        raise ValueError(f"Unsafe storage path: {raw!r}")
    return clean
