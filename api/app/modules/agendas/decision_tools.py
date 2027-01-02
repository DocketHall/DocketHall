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
"""What the assistant finds in the register of decisions."""
from __future__ import annotations

from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import text_arg
from ...text.untrusted_text import wrap_untrusted
from .decisions import find_decisions

_MOST = 20


def search_decisions_tool(call: ToolCall) -> ToolResult:
    """Who does not manage agendas finds only the decisions of published meetings, as on the screen."""
    args = call.args
    found = find_decisions(
        call.conn, call.user, text_arg(args, "query"), text_arg(args, "body"), False, bool(args.get("only_unfinished")), _MOST + 1, 0,
    )
    return (
        {
            "ok": True,
            "more_were_found": len(found) > _MOST,
            "decisions": [
                {
                    "agenda_id": d["agenda_id"], "meeting": d["agenda_title"], "body": d["body"], "meeting_date": d["meeting_date"],
                    "item": wrap_untrusted(d["title"]), "number": wrap_untrusted(d["number"]), "motion": wrap_untrusted(d["motion"]),
                    "result": wrap_untrusted(d["minutes_action"]), "moved_by": wrap_untrusted(d["minutes_motion_by"]),
                    "seconded_by": wrap_untrusted(d["minutes_second_by"]), "count": wrap_untrusted(d["minutes_vote"]),
                    "votes": wrap_untrusted(d["votes"]), "minutes_are_approved": bool(d["minutes_approved"]),
                    "minutes_link": f"/api/agendas/{d['agenda_id']}/minutes.pdf",
                    "follow_ups": [
                        {"what": wrap_untrusted(f["title"]), "who": wrap_untrusted(f["assigned_to"]), "due": f["target_date"], "status": f["todo_status"]}
                        for f in d["follow_ups"]
                    ],
                }
                for d in found[:_MOST]
            ],
        },
        None,
    )
