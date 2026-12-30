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

"""Public comments."""

from __future__ import annotations

import unittest
from tests.support.agendas import COMING
from tests.support.questions import agree

from pydantic import ValidationError


def test_public_agenda_comment_prevents_spoofing_and_caps_length(admin_client, applicant_client):
    prefs = admin_client.get("/api/agendas/preferences").json()
    cats = prefs.get("categories") or []
    final_cat = next(
        (c["name"] for c in cats if isinstance(c, dict) and (c.get("is_final") or c.get("name", "").lower().startswith("finalized"))),
        cats[-1]["name"] if cats else "Finalized Agenda",
    )
    body_name = (prefs.get("bodies") or ["City Council"])[0]
    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Security Comment Test", "body": body_name, "meeting_date": COMING},
    ).json()
    ag_id = ag["id"]
    fin = agree(admin_client, "PATCH", f"/api/agendas/{ag_id}", json={"status": final_cat})
    assert fin.status_code == 200, fin.text

    # A resident cannot comment as "Mayor Smith"
    res = applicant_client.post(
        f"/api/agendas/public/{ag_id}/comments",
        json={"author_name": "Mayor Smith", "body": "Legitimate comment on item."},
    )
    assert res.status_code == 400, res.text
    assert res.json()["detail"][0]["loc"] == ["body", "author_name"]
    speaker = applicant_client.post(
        f"/api/agendas/public/{ag_id}/speakers", json={"speaker_name": "Mayor Smith", "email": "pat@example.com"})
    assert (speaker.status_code, speaker.json()["detail"][0]["loc"]) == (400, ["body", "speaker_name"])

    # Over-length body (>5000 chars) must be rejected (422)
    too_long = applicant_client.post(
        f"/api/agendas/public/{ag_id}/comments",
        json={"body": "x" * 5001},
    )
    assert too_long.status_code == 422


class PublicCommentsTests(unittest.TestCase):
    def test_public_comment_and_minutes_models_enforce_bounds(self) -> None:
        from app.modules.agendas.comments import PublicCommentIn
        from app.modules.agendas.minutes import SendMinutesForApprovalIn

        with self.assertRaises(ValidationError):
            PublicCommentIn(author_name="a" * 201, body="Valid comment")
        with self.assertRaises(ValidationError):
            SendMinutesForApprovalIn(target_agenda_id=2, title="t" * 301)


def test_the_public_agenda_is_never_shown_from_an_old_copy(admin_client, anon_client):
    from tests.support.agendas import finalize, make_agenda

    agenda = make_agenda(admin_client)["id"]
    finalize(admin_client, agenda)
    assert anon_client.get(f"/api/agendas/public/{agenda}").headers["Cache-Control"] == "no-cache"
