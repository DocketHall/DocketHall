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

"""What staff and applicants are told comes next: everything in the way at once, and where it is settled."""
"""Questions asked for one item of a category, after the questions of the category itself."""
import pytest

from tests.support.payments import ok, sql, uid
from tests.support.permits import pdf_text, set_status
from tests.support.questions import agree

URL = "/api/permits"
LOT = {"key": "lot", "label": "Lot size", "type": "text", "required": True}
HEIGHT = {"key": "height", "label": "Fence height", "type": "number", "required": True}


def keys(row):
    return [question["key"] for question in row["custom_fields"]]


def add_item(admin, kind, *questions):
    return ok(admin.post(f"{URL}/admin/uses", json={"permit_type_id": kind["id"], "name": f"Item {uid()}", "custom_fields": list(questions)}), 201)


def add_category(admin, *questions):
    return ok(admin.post(f"{URL}/admin/types", json={"name": f"Type {uid()}", "custom_fields": list(questions)}), 201)


def change(admin, what, row, **values):
    return admin.patch(f"{URL}/admin/{what}/{row['id']}", json=values)


@pytest.fixture
def kind(admin_client):
    return add_category(admin_client, LOT)


@pytest.fixture
def fence(admin_client, kind):
    return add_item(admin_client, kind, HEIGHT)


@pytest.fixture
def deck(admin_client, kind):
    return add_item(admin_client, kind)


def apply(client, item, answers, **more):
    return client.post(URL, json={
        "permit_type_id": item["permit_type_id"], "permit_use_id": item["id"], "applicant_name": "Alex Applicant",
        "property_address": "1 Main St", "accepted_terms": True, "custom_data": answers, **more})


def missing(res):
    assert res.status_code == 400, res.text
    return res.json()["detail"][0]["loc"][-1]


def test_an_application_answers_the_questions_of_its_category_and_its_own_item(applicant_client, fence, deck):
    assert missing(apply(applicant_client, fence, {"lot": "1 acre"})) == "height"
    assert missing(apply(applicant_client, fence, {"height": "6"})) == "lot"
    both = {"lot": "1 acre", "height": "6"}
    assert ok(apply(applicant_client, fence, both), 201)["custom_data"] == both
    assert ok(apply(applicant_client, deck, {"lot": "1 acre"}), 201)["custom_data"] == {"lot": "1 acre"}


def test_a_draft_is_checked_when_it_is_sent(applicant_client, fence):
    draft = ok(apply(applicant_client, fence, {"lot": "1 acre"}, save_as_draft=True), 201)
    assert missing(applicant_client.post(f"{URL}/{draft['id']}/submit")) == "height"
    ok(applicant_client.patch(f"{URL}/{draft['id']}/draft", json={"custom_data": {"height": "6"}}))
    assert ok(applicant_client.post(f"{URL}/{draft['id']}/submit"))["custom_data"] == {"lot": "1 acre", "height": "6"}


def test_a_corrected_application_is_checked_also_when_the_item_is_retired(admin_client, applicant_client, fence):
    permit = ok(apply(applicant_client, fence, {"lot": "1 acre", "height": "6"}), 201)
    ok(change(admin_client, "uses", fence, is_active=False))
    set_status(permit, "needs_info")
    sql("UPDATE permits SET custom_data = '{\"lot\": \"1 acre\"}' WHERE id = %s", permit["id"])
    assert missing(applicant_client.post(f"{URL}/{permit['id']}/resubmit")) == "height"


def test_a_renewal_keeps_the_answers(admin_client, applicant_client, fence):
    both = {"lot": "1 acre", "height": "6"}
    permit = ok(apply(applicant_client, fence, both), 201)
    set_status(permit, "expired")
    assert ok(agree(admin_client, "POST", f"{URL}/{permit['id']}/renew"), 201)["custom_data"] == both


def test_the_pdf_prints_the_questions_of_both(admin_client, applicant_client, fence):
    permit = ok(apply(applicant_client, fence, {"height": "6", "lot": "1 acre"}), 201)

    def printed():
        return pdf_text(applicant_client.get(f"{URL}/{permit['id']}/pdf").content)

    assert "Lotsize:1acreFenceheight:6" in printed()
    # A question that is taken out leaves its answer.
    ok(change(admin_client, "uses", fence, custom_fields=[]))
    assert ok(applicant_client.get(f"{URL}/{permit['id']}"))["custom_data"] == {"height": "6", "lot": "1 acre"}
    assert "6" in printed().split("Lotsize:1acre")[1]


def test_the_pdf_asks_what_its_own_item_asks(admin_client, applicant_client, kind, fence):
    joists = add_item(admin_client, kind, {"key": "joists", "label": "Joist spacing", "type": "text"})
    for item, answers, printed in ((fence, {"height": "6"}, "Fenceheight:6"), (joists, {"joists": "16"}, "Joistspacing:16")):
        permit = ok(apply(applicant_client, item, {"lot": "1 acre", **answers}), 201)
        assert printed in pdf_text(applicant_client.get(f"{URL}/{permit['id']}/pdf").content)


def test_the_public_catalog_lists_them_by_item(anon_client, fence, deck):
    uses = {use["id"]: use for use in ok(anon_client.get(f"{URL}/public/catalog"))["uses"]}
    assert (keys(uses[fence["id"]]), keys(uses[deck["id"]])) == (["height"], [])


def test_a_change_of_something_else_leaves_them(admin_client, kind, fence):
    assert keys(ok(change(admin_client, "uses", fence, description="Wood"))) == ["height"]
    assert keys(ok(change(admin_client, "types", kind, description="All"))) == ["lot"]


def test_no_two_questions_of_one_application_share_a_key(admin_client, kind, fence, deck):
    """An answer is stored by its key. A question that is there keeps it; the new one gets another."""
    item = ok(change(admin_client, "uses", fence, custom_fields=[HEIGHT, {**LOT, "label": "Lot line"}]))
    assert keys(item) == ["height", "lot_2"]
    category = ok(change(admin_client, "types", kind, custom_fields=[LOT, {**HEIGHT, "label": "Height of the house"}]))
    assert keys(category) == ["lot", "height_2"]
    assert keys(add_item(admin_client, kind, LOT)) == ["lot_1"]
    # Saved again, each keeps the key it has.
    assert keys(ok(change(admin_client, "uses", fence, custom_fields=item["custom_fields"]))) == ["height", "lot_2"]
    # Two items are never asked together.
    assert keys(ok(change(admin_client, "uses", deck, custom_fields=[HEIGHT]))) == ["height"]


def test_a_new_key_is_free_also_when_the_first_choice_is_taken(admin_client):
    category = add_category(admin_client, LOT, {**LOT, "key": "lot_1"})
    assert keys(add_item(admin_client, category, LOT)) == ["lot_2"]


def test_an_item_moves_only_to_a_category_that_asks_something_else(admin_client, fence):
    clashing, other = add_category(admin_client, HEIGHT), add_category(admin_client, LOT)
    assert change(admin_client, "uses", fence, permit_type_id=clashing["id"]).status_code == 409
    moved = ok(change(admin_client, "uses", fence, permit_type_id=other["id"]))
    assert (moved["permit_type_id"], keys(moved)) == (other["id"], ["height"])
    assert change(admin_client, "uses", {"id": 999999}, name="None").status_code == 404
