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

"""A personal access token may do what its permissions say, and nothing just because of whose it is."""

import pytest

from tests.support.accounts import browser, make_user
from tests.support.payments import make_permit, ok, post_bill, sql, uid


@pytest.fixture()
def token(api_client, monkeypatch):
    """A clerk with a confirmed address, and a browser that sends only their token, which may view agendas."""
    from app.auth import tokens
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    user = make_user("admin_staff", email=f"{uid().lower()}@example.com", email_verified=True)
    sql("""UPDATE users SET permissions = '["tokens.use", "agendas.view"]' WHERE id = %s""", user["id"])
    with pool.connection() as conn:
        made = tokens.create_token(conn, user, name="t", scopes=["agendas.view"], access_mode="read_write", expires_in_days=7)
    secret = next(value for value in (made if isinstance(made, tuple) else made.values()) if str(value).startswith("dh_pat_"))
    client = browser()
    client.headers["Authorization"] = f"Bearer {secret}"
    assert ok(client.get("/api/me"))["auth_method"] == "pat"
    return client, user


def test_in_person_is_none_for_a_token():
    from app.auth.sessions import in_person

    person = {"id": 1}
    assert in_person(person) is person
    assert in_person(None) is None
    assert in_person({"id": 1, "auth_method": "pat"}) is None


def test_a_verified_owner_is_there_in_person():
    from app.payable import is_verified_owner

    owner = {"email": "Pat@example.com", "email_verified": True}
    assert is_verified_owner(owner, "pat@example.com")
    assert not is_verified_owner({**owner, "auth_method": "pat"}, "pat@example.com")


def test_a_token_does_not_open_its_owners_bill(token, admin_client):
    client, user = token
    bill = post_bill(admin_client, {"payer_name": "Pat", "payer_email": user["email"], "bill_type": "utility", "amount_due": "$10.00",
                                    "description": "Water"})
    url = f"/api/payments/public/bills/{bill['reference_number']}/receipt.pdf"
    assert client.get(url).status_code == 404


def test_a_token_does_not_pay_as_the_applicant(token, admin_client, applicant_client):
    from fastapi import HTTPException

    from app.db import pool
    from app.modules.permits.online_payments import _permit_charge

    permit = make_permit(admin_client, applicant_client)
    owner = sql("SELECT applicant_user_id FROM permits WHERE id = %s", permit["id"])[0]
    with pool.connection() as conn, pytest.raises(HTTPException) as refused:
        _permit_charge(conn, permit["id"], "", {"id": owner, "username": "x", "permissions": ["agendas.view"], "auth_method": "pat"}, "")
    assert refused.value.status_code == 401


def test_what_a_token_files_is_not_filed_as_its_owner(token):
    client, user = token
    ok(client.post("/api/complaints/public", json={
        "subject_property_address": "9 Elm St", "conduct_description": "Tall weeds", "complainant_name": "Someone Else",
        "complainant_email": "else@example.com"}))
    assert sql("SELECT complainant_user_id FROM complaints ORDER BY id DESC LIMIT 1") == (None,)
