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


"""When something outside fails, people are told so without the inner details, which can hold keys and addresses."""

import pytest

from app.ai_assistant import conversation
from app.credentials.crypto import encrypt_secret
from tests.support.payments import set_on_bill, sql
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401
from tests.support.questions import agree

SECRET = "refused by 10.0.0.7 with key sk-12345"


@pytest.fixture()
def failing_provider(monkeypatch, api_client):

    def fail(*_args, **_kwargs):
        raise RuntimeError(SECRET)

    monkeypatch.setenv("GEMINI_API_KEY", "key")
    monkeypatch.setattr(conversation, "call_gemini", fail)
    monkeypatch.setattr(conversation, "stream_gemini_or_meta", fail)


def test_the_assistant(failing_provider, admin_client):
    from fastapi.testclient import TestClient

    client = TestClient(admin_client.app, headers=dict(admin_client.headers), cookies=admin_client.cookies, raise_server_exceptions=False)
    res = client.post("/api/ai/command/stream", json={"prompt": "Hello"})
    assert "fail" in res.text.lower() or res.status_code >= 500
    assert "sk-12345" not in res.text


def test_the_print_service(admin_client, monkeypatch):
    from app.modules.utilities import mailing as utility_mailing

    def fail(*_args):
        raise RuntimeError(SECRET)

    sql("INSERT INTO core_integrations (provider, enabled, api_key) VALUES ('print_mail', TRUE, %s)", encrypt_secret("key"))
    bill = sql("INSERT INTO municipal_bills (bill_type, reference_number, payer_name, amount_due_cents) "
               "VALUES ('utility', 'UTIL-1', 'Pat', 1000) RETURNING id")[0]
    set_on_bill(bill, batch_id="B1", statement_meta={
        "mailing_address_line1": "1 Elm St", "mailing_city": "Oakridge", "mailing_state": "MN", "mailing_zip": "55000"})
    monkeypatch.setattr(utility_mailing, "_send_letter_to_print_mail_api", fail)
    res = agree(admin_client, "POST", "/api/utilities/batches/B1/mail")
    assert res.json()["errors"] == [{"reference_number": "UTIL-1", "error": "Print & Mail dispatch failed; check server logs"}]
