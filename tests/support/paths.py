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

"""Where things are, whatever folder a test lives in."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def stylesheet() -> str:
    """web/app.css with the files it imports put in place, in cascade order."""
    web = REPO / "web"
    return re.sub(
        r"^@import '\./([^']+)';$",
        lambda m: (web / m.group(1)).read_text(encoding="utf-8"),
        (web / "app.css").read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
