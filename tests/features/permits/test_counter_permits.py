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

"""A permit staff type in at the counter is somebody else's, unless it carries the staff member's own address."""

import pytest

from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok
from tests.support.permits import sign_up


@pytest.fixture()
def sent(monkeypatch):
    return collect(monkeypatch)


@pytest.fixture()
def clerk(api_app):
    return sign_up(api_app, "non_admin_staff", "permits.manage", "permits.submit")


def do_everything(admin, permit):
    """What normally sends the applicant something."""
    url = f"/api/permits/{permit['id']}"
    ok(admin.patch(url, json={"status": "approved"}))
    ok(admin.post(f"{url}/inspections", json={"inspection_type": "Final", "scheduled_date": "2099-03-05"}), 201)
    return ok(admin.post(f"{url}/messages", json={"body": "Please call"}), 201)


def test_with_no_address_for_the_applicant_nobody_is_told_instead(admin_client, clerk, sent):
    permit = make_permit(admin_client, clerk, applicant_phone="555-010-0100")
    assert do_everything(admin_client, permit)["told"] == "No email address was given, so tell them yourself."
    assert to(sent, clerk.user["email"]) == []


def test_the_address_staff_typed_is_told_and_may_make_an_account(admin_client, clerk, sent):
    permit = make_permit(admin_client, clerk, applicant_email="walkin@example.com")
    (receipt,) = to(sent, "walkin@example.com")
    assert "create an account with this email address" in receipt["body"]
    assert do_everything(admin_client, permit)["told"] == "walkin@example.com was emailed."
    assert len(to(sent, "walkin@example.com")) == 4
    assert to(sent, clerk.user["email"]) == []


def test_staff_who_apply_for_themselves_are_told_and_have_an_account_already(admin_client, clerk, sent):
    permit = make_permit(admin_client, clerk, applicant_email=clerk.user["email"].upper())
    (receipt,) = [m for m in sent if "Application Received" in m["subject"]]
    assert "create an account" not in receipt["body"]
    assert do_everything(admin_client, permit)["told"].endswith(" was emailed.")


def test_an_applicants_typed_address_is_still_not_trusted(admin_client, applicant_client, sent):
    permit = make_permit(admin_client, applicant_client, applicant_email="someone.else@example.com")
    do_everything(admin_client, permit)
    assert to(sent, "someone.else@example.com") == []
