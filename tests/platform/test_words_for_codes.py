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

"""One list of words for the codes in the database, on screens, papers and emails alike."""

import pytest

from app.text.words import in_sentence, words_for
from tests.support.payments import make_bill, ok, sql


@pytest.mark.parametrize(("kind", "code", "words", "within"), [
    ("payment_method", "ach", "ACH / Bank Transfer", "ACH / bank transfer"),
    ("bill_status", "certified_to_tax", None, None),
    ("record_status", "never_listed", "Never listed", "never listed"),
    ("payment_method", "ACH transfer", "ACH transfer", "ACH transfer"),
    ("record_status", "a_new_thing", "A new thing", "a new thing"),
    ("record_status", None, "", ""),
])
def test_a_code_has_words(kind, code, words, within):
    said = words_for(kind, code)
    assert "_" not in said and "_" not in in_sentence(kind, code)
    if words is not None:
        assert (said, in_sentence(kind, code)) == (words, within)


@pytest.mark.parametrize(("sent", "stored"), [("Card", "card"), ("", "check"), ("Money Order", "money_order")])
def test_a_payment_method_is_stored_as_its_code(admin_client, sent, stored):
    bill = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "1.00", "payment_method": sent}))
    assert sql("SELECT payment_method FROM municipal_bills WHERE id = %s", bill["id"])[0] == stored


@pytest.mark.parametrize("sent", ["stripe", "barter"])
def test_staff_cannot_record_a_method_that_is_not_listed(admin_client, sent):
    bill = make_bill(admin_client)
    answer = admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "1.00", "payment_method": sent})
    assert answer.status_code == 422 and "Money Order" in answer.text and "money_order" not in answer.text
