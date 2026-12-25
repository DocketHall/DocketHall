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
"""The answers an applicant gave, as they are printed on the permit."""

import pytest

from tests.support.payments import ok, uid
from tests.support.permits import pdf_text

QUESTIONS = [
    {"key": "height", "label": "Fence height", "type": "number"},
    {"key": "why", "label": "Reason", "type": "textarea"},
    {"key": "wetland", "label": "Near a wetland", "type": "yes_no_explain"},
    {"key": "surfaces", "label": "Hard surfaces", "type": "impervious_table", "rows": ["Garage", "Patio"]},
]


@pytest.fixture
def printed(admin_client, applicant_client):
    """The text of the PDF of a permit with these answers, without spaces."""
    def make(**answers):
        kind = ok(admin_client.post("/api/permits/admin/types", json={"name": f"Type {uid()}", "custom_fields": QUESTIONS}), 201)
        use = ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": f"Use {uid()}"}), 201)
        permit = ok(applicant_client.post("/api/permits", json={
            "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Alex Applicant",
            "property_address": "1 Main St", "accepted_terms": True, "custom_data": answers}), 201)
        res = applicant_client.get(f"/api/permits/{permit['id']}/pdf")
        assert res.status_code == 200, res.text
        return pdf_text(res.content)
    return make


def test_each_answer_stands_with_its_question_in_the_order_of_the_form(printed):
    text = printed(
        surfaces={"Patio": {"existing": "100", "proposed": "250", "change": "150"}, "Garage": {"existing": "400"}},
        wetland={"answer": "yes", "explanation": "Creek behind\nthe <shed>"}, why="Dogs & deer", height="6",
    )
    assert "Fenceheight:6Reason:Dogs&deerNearawetland:YESCreekbehindthe<shed>Hardsurfaces" in text
    assert "Garage400NotgivenNotgivenPatio100250150" in text


def test_a_zero_is_an_answer_and_an_empty_box_is_not(printed):
    text = printed(height=0, why="", surfaces={"Garage": {"existing": 0, "proposed": "0", "change": ""}})
    assert "Fenceheight:0Reason:Notgiven" in text
    assert "Garage00NotgivenPatioNotgivenNotgivenNotgiven" in text


def test_an_application_without_answers_has_no_part_for_them(printed):
    assert "SupplementalApplicationDetails" not in printed()
