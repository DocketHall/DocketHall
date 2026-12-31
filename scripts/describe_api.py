#!/usr/bin/env python3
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
"""Write web/openapi.json, from which the web app's types are made. Run it after a change to what an endpoint takes or answers.

tests/rules/test_api_description.py fails while the file is out of date.
"""
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
TARGET = REPO / "web" / "openapi.json"
# Limits, titles and explanations say nothing about the type.
_NOT_A_TYPE = {
    "title", "description", "summary", "tags", "operationId", "pattern", "minLength", "maxLength", "minItems", "maxItems",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
}


def _types_only(part: Any) -> Any:
    """Without those words. A field may have one of them as its name, so what is inside ``properties`` stays."""
    if isinstance(part, list):
        return [_types_only(one) for one in part]
    if not isinstance(part, dict):
        return part
    return {
        key: {name: _types_only(field) for name, field in value.items()} if key == "properties" else _types_only(value)
        for key, value in part.items() if key not in _NOT_A_TYPE
    }


def description() -> str:
    """One line for each endpoint and each type, so that a change shows as the lines it is about."""
    sys.path.insert(0, str(REPO / "api"))
    from app.main import app

    api = app.openapi()
    paths = {}
    for path, methods in api["paths"].items():
        for method, operation in methods.items():
            answers = {code: {"description": "", **_types_only(answer)} for code, answer in operation["responses"].items() if code != "422"}
            paths.setdefault(path, {})[method] = {**_types_only(operation), "responses": answers}
    lines = lambda parts: ",\n".join(f"{json.dumps(name)}: {json.dumps(parts[name], sort_keys=True)}" for name in sorted(parts))  # noqa: E731
    return (
        f'{{"openapi": "{api["openapi"]}", "info": {{"title": "DocketHall", "version": ""}},\n"paths": {{\n{lines(paths)}\n}},\n'
        f'"components": {{"schemas": {{\n{lines({k: _types_only(v) for k, v in api["components"]["schemas"].items()})}\n}}}}}}\n'
    )


if __name__ == "__main__":
    TARGET.write_text(description(), encoding="utf-8")
    print(f"Wrote {TARGET.relative_to(REPO)}")
