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

"""The server and the browser write the same text alike. web/src/core/__tests__/writtenAlike.test.js reads the same samples."""

import json

import pytest

from app.values.civic_time import clock_in_words
from app.answers.csv_utils import csv_safe
from app.values.dates import dates_in, in_words
from app.values.slugs import slugify
from app.saving.two_editors import mark
from tests.support.paths import REPO

_SAMPLES = json.loads((REPO / "tests/fixtures/written_alike.json").read_text(encoding="utf-8"))
_WRITERS = {
    "clock_times": clock_in_words, "days": in_words, "dates_in_text": dates_in, "csv_cells": csv_safe,
    "slugs": lambda text: slugify(text, tag_lost=False), "opened_marks": mark,
}


@pytest.mark.parametrize(("kind", "typed", "written"), [(kind, *pair) for kind in _WRITERS for pair in _SAMPLES[kind]])
def test_the_server_writes_the_sample(kind, typed, written):
    assert _WRITERS[kind](typed) == written
