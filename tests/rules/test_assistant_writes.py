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

"""What the assistant changes, it changes through the function that the screen's route calls.

So the checks, questions, history, emails and webhooks are the same: docs/decisions/0004-one-owner-per-rule.md. A tool may
prepare the arguments and read. It writes nothing itself, calls no plain query that writes, and calls no other function
that writes unless a route calls that one too. What one module offers another is not followed: see tests/support/call_graph.py.
"""

import ast
import re
from functools import cache

import pytest

from tests.support.call_graph import calls, functions, reached_from, routes

_TOOL_FILE = re.compile(r"(modules/\w+/(tools|handlers)|modules/\w+_tools|ai_assistant/\w+_tools)\.py:")
_QUERY_FILE = re.compile(r"queries\.py:")
_SQL_WRITE = re.compile(r"\b(?:INSERT INTO|UPDATE \S+ SET|DELETE FROM)\b")
_HELPERS = {"insert_row", "insert_row_if_new", "upsert_row", "update_row"}

# What no route calls, with the reason. Take a line away when a screen gets the action too.
_NO_SCREEN = {
    "modules/agendas/publishing.py:finalize_agenda": "The screen reaches it through edit_agenda, which saves the new category.",
    "modules/agendas/services.py:merge_items": "No screen merges two agenda items.",
    "modules/reservations/reservation_requests.py:enter_request":
        "No screen lets staff type in a request. It shares all but the sender with what the public page calls.",
    "modules/communications/blog/queries.py:first_category_id": "The screen makes staff choose a category. This finds one, or makes the first.",
}


@cache
def _writes_itself(function):
    return any(
        (isinstance(node, ast.Constant) and isinstance(node.value, str) and _SQL_WRITE.search(node.value))
        or (isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] in _HELPERS)
        for node in ast.walk(functions()[function])
    )


def _writes(function):
    return any(name in functions() and _writes_itself(name) for name in reached_from(function))


@cache
def _tool_functions():
    found = {name for name in functions() if _TOOL_FILE.match(name)}
    assert len(found) > 80, "The check no longer finds the tools"
    return found


def test_a_tool_writes_nothing_itself():
    own = sorted(name for name in _tool_functions() if _writes_itself(name))
    assert not own, f"Call the function that the screen's route calls instead: {own}"


def test_a_tool_changes_data_only_through_what_a_route_calls():
    of_screens = {used for route in routes() for used in (route, *calls(route)) if not _QUERY_FILE.search(used)}
    writers = {used for tool in _tool_functions() for used in calls(tool) - _tool_functions() if _writes(used)}
    assert len(writers) > 30, "The check no longer finds what the tools call"
    assert writers - of_screens == set(_NO_SCREEN), "Move the route's work into a function beside it, and call that from both"


def test_a_tool_misses_no_demo_check_that_only_the_route_makes():
    check = "auth/config.py:require_not_demo_mode"
    checked = {used for route in routes() if check in calls(route) for used in calls(route) if _writes(used)}
    used_by_tools = {used for tool in _tool_functions() for used in calls(tool) - _tool_functions()}
    missed = sorted(used for used in checked & used_by_tools if check not in reached_from(used))
    assert not missed, f"Make the check in the function that both call: {missed}"


def test_a_tool_that_changes_data_reports_and_logs_like_every_other():
    from app.ai_assistant.catalog import all_tools

    other = [tool.name for tool in all_tools() if tool.changes_data and "rest_action" not in tool.action.__qualname__]
    assert not other, f"Wrap the action in tool_helpers.rest_action: {other}"


def test_a_tool_that_changes_data_has_no_handler():
    from app.registry.module_parts import AssistantTool

    AssistantTool(name="look", description="", permissions=(), handler=lambda _call: ({}, None), changes_data=False)
    with pytest.raises(ValueError, match="paint changes data"):
        AssistantTool(name="paint", description="", permissions=(), handler=lambda _call: ({}, None))
