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
"""The words of the generated minutes."""

from tests.support.agendas import HELD, make_agenda, patch_agenda
from tests.support.payments import ok
from tests.support.permits import pdf_text


def test_the_minutes_print_who_came_and_what_was_decided(admin_client):
    meeting = make_agenda(admin_client, "Crosswalk", "Budget", "Parking", title="March meeting")
    url = f"/api/agendas/{meeting['id']}"
    patch_agenda(admin_client, meeting["id"], minutes_attendance="Present: Lee\nAbsent: Kim", minutes_notes="Opened at 7:00 <sharp>")
    decided = (
        {"minutes_action": "Approved", "minutes_motion_by": "Lee", "minutes_second_by": "Ito", "minutes_vote": "4-1", "minutes_notes": "Paint in May"},
        {"minutes_action": "Tabled", "minutes_second_by": "Kim"},
    )
    for item, minutes in zip(meeting["items"], decided, strict=False):
        ok(admin_client.patch(f"{url}/items/{item['id']}", json=minutes))
    draft = pdf_text(admin_client.get(f"{url}/minutes.pdf").content)
    for part in (
        "Marchmeeting", "Attendance&RollCallPresent:LeeAbsent:Kim", "GeneralMeetingNotesOpenedat7:00<sharp>",
        "1.CrosswalkAction:ApprovedMotion:Lee(Second:Ito)Vote:4-1PaintinMay",
        "2.BudgetAction:TabledSecond:Kim", "3.ParkingNoactionornotesrecorded.",
    ):
        assert part in draft, part
    assert draft.count("NewBusiness") == 1
    assert "(PENDINGAPPROVAL)" in draft and "Attestation" not in draft
    patch_agenda(admin_client, meeting["id"], meeting_date=HELD, minutes_status="approved")
    final = pdf_text(admin_client.get(f"{url}/minutes.pdf").content)
    assert "MEETINGMINUTES(APPROVED)" in final and "PENDING" not in final
    assert "Approvedpublicminutesfor" in final and f"(MeetingID#{meeting['id']})" in final
