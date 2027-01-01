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

"""The tables a city starts with are frozen: every city has recorded them as version 0000 and never makes them again."""
"""``web/openapi.json`` is what the web app's types are made from, so it says what the API does today."""

import sys

from tests.support.paths import REPO

sys.path.insert(0, str(REPO / "scripts"))

from describe_api import TARGET, description  # noqa: E402


def test_the_description_of_the_api_is_up_to_date():
    # Not a comparison of the texts: the difference would fill many screens.
    same = TARGET.read_text(encoding="utf-8") == description()
    assert same, "Run scripts/describe_api.py, and `npm run types` in web/."


def test_every_type_has_a_name_of_its_own():
    """FastAPI puts the file into the name when two models have the same, and the web app would have to use that."""
    from app.main import app

    double = [name for name in app.openapi()["components"]["schemas"] if "__" in name and not name.startswith("Body_")]  # those are forms
    assert not double, f"Give these another name: {double}"
