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
"""Staff record what became of the deposit of a rental."""

import csv
import io

import pytest

from tests.support.days import day
from tests.support.integrations import audits
from tests.support.mailbox import working_mail
from tests.support.payments import make_reservation, ok, sql
from tests.support.questions import agree, question

LIST = "/api/calendar/reservations"


def _rental(deposit_cents=20000, payment_status="paid", on=-1, **more):
    made = make_reservation(payment_status=payment_status, **more)
    sql("UPDATE facility_reservations SET deposit_cents = %s, event_date = %s WHERE id = %s", deposit_cents, day(on), made["id"])
    return {**made, "url": f"{LIST}/{made['id']}/deposit"}


def _to_return(client):
    return {r["id"] for r in ok(client.get(LIST, params={"status": "deposit_to_return"}))}


def test_a_deposit_is_given_back(admin_client, monkeypatch):
    mail = working_mail(monkeypatch)
    hall = _rental()
    assert hall["id"] in _to_return(admin_client)
    body = {"returned_cents": "$200", "reference": "5510"}
    asked = question(admin_client.post(hall["url"], json=body))
    assert "The $200.00 deposit was given back." in asked["because"] and "pat@example.com is emailed about it." in asked["because"]
    saved = ok(agree(admin_client, "POST", hall["url"], json=body))
    assert (saved["deposit_returned_cents"], saved["deposit_settled_on"], saved["deposit_reference"]) == (20000, day(0), "5510")
    assert saved["told"] == "pat@example.com was emailed."
    to, subject, text = mail()[-1]
    assert to == "pat@example.com" and hall["number"] in subject and "5510" in text and "Why the city kept money" not in text
    assert hall["id"] not in _to_return(admin_client)
    assert [entry[1] for entry in audits("calendar.reservation_deposit")] == ["calendar.reservation_deposit"]


def test_the_city_keeps_some_of_it_and_says_why(admin_client, monkeypatch):
    mail = working_mail(monkeypatch)
    hall = _rental()
    ok(agree(admin_client, "POST", hall["url"], json={"returned_cents": 15000, "reference": "5510", "kept_reason": "A broken window"}))
    text = mail()[-1][2]
    assert "$150.00 of the $200.00 deposit was given back, and the city kept $50.00." in text and "A broken window" in text


def test_the_city_keeps_all_of_it(admin_client):
    hall = _rental()
    saved = ok(agree(admin_client, "POST", hall["url"], json={"returned_cents": 0, "reference": "5510", "kept_reason": "Fire damage"}))
    assert (saved["deposit_returned_cents"], saved["deposit_reference"], saved["deposit_kept_reason"]) == (0, "", "Fire damage")


@pytest.mark.parametrize("body, said", [
    ({"returned_cents": 20001, "reference": "1"}, "no more than that"),
    ({"returned_cents": 20000}, "Enter the check number or receipt"),
    ({"returned_cents": 19999, "reference": "1"}, "Write why the city keeps"),
    ({"returned_cents": 20000, "reference": "1", "settled_on": 2}, "today or an earlier day"),  # in two days
])
def test_what_is_refused(admin_client, body, said):
    when = {"settled_on": day(body["settled_on"])} if "settled_on" in body else {}  # the city's day is known once a test runs
    refused = admin_client.post(_rental()["url"], json={**body, **when})
    assert refused.status_code == 400 and said in refused.text


@pytest.mark.parametrize("rental", [{"payment_status": "unpaid"}, {"payment_status": "waived"}, {"deposit_cents": 0}])
def test_only_a_deposit_that_was_paid_is_recorded(admin_client, rental):
    hall = _rental(**rental)
    assert hall["id"] not in _to_return(admin_client)
    refused = admin_client.post(hall["url"], json={"returned_cents": 0, "kept_reason": "Damage"})
    assert refused.status_code == 409 and "No deposit was paid" in refused.text


def test_only_a_rental_that_is_over_has_a_deposit_to_return(admin_client):
    today, cancelled = _rental(on=0), _rental(on=5, status="cancelled")
    listed = _to_return(admin_client)
    assert today["id"] not in listed and cancelled["id"] in listed


def test_it_is_recorded_once_until_it_is_undone(admin_client):
    hall = _rental()
    body = {"returned_cents": 20000, "reference": "5510"}
    nothing = admin_client.delete(hall["url"])
    assert nothing.status_code == 409 and "Nothing is recorded" in nothing.text
    ok(agree(admin_client, "POST", hall["url"], json=body))
    again = admin_client.post(hall["url"], json=body)
    assert again.status_code == 409 and "already recorded" in again.text
    unpaid = admin_client.patch(f"{LIST}/{hall['id']}", json={"payment_status": "unpaid"})
    assert unpaid.status_code == 409 and "Undo that" in unpaid.text
    undone = ok(agree(admin_client, "DELETE", hall["url"]))
    assert (undone["deposit_returned_cents"], undone["deposit_settled_on"], undone["deposit_reference"]) == (None, "", "")
    assert hall["id"] in _to_return(admin_client)
    ok(agree(admin_client, "POST", hall["url"], json=body))


def test_the_ledger_does_not_count_what_was_given_back(admin_client):
    hall = _rental()
    ok(agree(admin_client, "POST", hall["url"], json={"returned_cents": 15000, "reference": "5510", "kept_reason": "A broken window"}))
    report = admin_client.get("/api/payments/reconciliation.csv", params={"bill_type": "reservation"}).content.decode("utf-8-sig")
    [line] = [row for row in csv.DictReader(io.StringIO(report)) if row["Reference #"] == hall["number"]]
    assert (line["Total Billed"], line["Collected"]) == ("$280.00", "$130.00")
