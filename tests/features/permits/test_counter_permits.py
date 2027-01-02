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

from tests.support.days import day
from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import set_status, sign_up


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
    ok(admin.post(f"{url}/inspections", json={"inspection_type": "Final", "scheduled_date": day()}), 201)
    return ok(admin.post(f"{url}/messages", json={"body": "Please call"}), 201)


def test_with_no_address_for_the_applicant_nobody_is_told_instead(admin_client, clerk, sent):
    permit = make_permit(admin_client, clerk, applicant_phone="555-010-0100")
    assert do_everything(admin_client, permit)["told"] == "No email address was given or confirmed, so tell them yourself."
    assert to(sent, clerk.user["email"]) == []


def test_the_address_staff_typed_is_told_and_may_make_an_account(admin_client, clerk, sent):
    make_permit(admin_client, clerk, applicant_email="another@example.com")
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


def test_an_address_counts_as_typed_by_staff_only_where_no_account_was(admin_client, api_app, sent):
    """An imported permit never had an account. An applicant who deleted theirs leaves an address that nobody proved."""
    from app.db import pool
    from app.modules.permits.applications.whose_permit import resolve_applicant_email

    gone = make_permit(admin_client, sign_up(api_app, "applicant"), applicant_email="unproven@example.com")
    sql("DELETE FROM users WHERE id = %s", gone["applicant_user_id"])
    imported = {"id": sql("INSERT INTO permits (permit_number, status, applicant_email) VALUES ('OLD-1', 'issued', 'old@example.com') RETURNING id")[0],
                "applicant_email": "old@example.com"}
    with pool.connection() as conn:
        assert resolve_applicant_email(conn, gone) == ""
        assert resolve_applicant_email(conn, imported) == "old@example.com"


def not_yet_verified(app):
    """A resident who may be given a permit only later, so that entering the permit does not do it."""
    resident = sign_up(app).user
    sql("UPDATE users SET email_verified = FALSE WHERE id = %s", resident["id"])
    return resident


def owner_after_linking(permit):
    from app.db import pool
    from app.modules.permits.applications.whose_permit import link_counter_applications

    with pool.connection() as conn, conn.transaction():
        link_counter_applications(conn)
    return sql("SELECT applicant_user_id FROM permits WHERE id = %s", permit["id"])[0]


def test_only_the_verified_resident_of_the_address_gets_a_counter_permit(admin_client, api_app, clerk):
    sign_up(api_app)  # somebody else, with another address
    resident = not_yet_verified(api_app)
    permit = make_permit(admin_client, clerk, applicant_email=resident["email"].upper())
    sql("UPDATE users SET email_verified = TRUE WHERE id = %s", resident["id"])
    for wrong, right in (("email_verified = FALSE", "email_verified = TRUE"), ("is_active = FALSE", "is_active = TRUE"),
                         ("role = 'non_admin_staff'", "role = 'applicant'")):
        sql(f"UPDATE users SET {wrong} WHERE id = %s", resident["id"])
        assert owner_after_linking(permit) == clerk.user["id"], wrong
        sql(f"UPDATE users SET {right} WHERE id = %s", resident["id"])
    set_status(permit, "draft")
    assert owner_after_linking(permit) == clerk.user["id"]
    set_status(permit, "submitted")
    assert owner_after_linking(permit) == resident["id"]


def test_a_permit_of_a_resident_or_without_a_typed_address_is_not_given_away(admin_client, applicant_client, api_app, clerk):
    resident = not_yet_verified(api_app)
    theirs = make_permit(admin_client, applicant_client, applicant_email=resident["email"])
    sql("UPDATE permits SET applicant_email_set_by = 'admin' WHERE id = %s", theirs["id"])
    unproven = make_permit(admin_client, clerk, applicant_email=resident["email"])
    sql("UPDATE permits SET applicant_email_set_by = '' WHERE id = %s", unproven["id"])
    sql("UPDATE users SET email_verified = TRUE WHERE id = %s", resident["id"])
    assert owner_after_linking(theirs) != resident["id"]
    assert owner_after_linking(unproven) == clerk.user["id"]
