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

"""What other features use of the assistant: a report for staff, written with a few of its read-only tools.

They import nothing else from this package.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException

from . import streaming
from .access import require_ai_module_enabled
from .conversation import NO_ANSWER, run_command
from .providers import load_gemini_config

__all__ = ["has_key", "place_for_staff", "require_ai_module_enabled", "write_report"]


def has_key() -> bool:
    return bool(load_gemini_config()[0])


@contextmanager
def place_for_staff() -> Iterator[None]:
    """Take one of the places that staff conversations use too, or refuse when all are taken."""
    if not streaming.STAFF_PLACES.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="Too many concurrent AI requests. Please try again shortly.")
    try:
        yield
    finally:
        streaming.STAFF_PLACES.release()


def write_report(prompt: str, user: dict, tools: set[str]) -> tuple[str, str]:
    """The report, empty if the model had nothing to say, and the model that wrote it."""
    report = run_command(prompt, [], user, allowed_tools=tools)["reply"].strip()
    return "" if report == NO_ANSWER else report, load_gemini_config()[1]
