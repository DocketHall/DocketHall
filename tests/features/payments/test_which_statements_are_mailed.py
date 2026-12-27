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

"""The mail service prints only statements that still ask for money, and staff agree to each batch of letters."""

import pytest

from tests.support.payments import import_batch, ok, sql
from tests.support.questions import agree, question as asked


@pytest.fixture()
def letters(monkeypatch):
    from app.modules.utilities import mailing

    sent = []
    monkeypatch.setattr(mailing, "_load_print_mail_runtime", lambda _conn: (True, "lob", "key", {}))
    monkeypatch.setattr(mailing, "render_utility_statement_pdf", lambda *_: b"%PDF-1.4")
    monkeypatch.setattr(mailing, "_send_letter_to_print_mail_api", lambda *a: sent.append(a[-1]) or f"ltr_{len(sent)}")
    return sent


def url_of(batch, **query):
    return f"/api/utilities/batches/{batch['batch_id']}/mail" + "".join(f"?{k}={v}" for k, v in query.items())


@pytest.mark.parametrize("status", ["paid", "waived", "rolled_over", "refunded", "certified_to_tax"])
def test_a_settled_statement_is_not_mailed(admin_client, letters, status):
    batch = import_batch(admin_client, rows=2)
    settled, open_one = batch["bills"]
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, settled["id"])
    question = asked(admin_client.post(url_of(batch)))
    assert question["title"] == f"Mail 1 statement of batch {batch['batch_id']} through lob?"
    assert question["because"][0] == "Left out: 1 with nothing left to pay."
    assert ok(agree(admin_client, "POST", url_of(batch)))["sent_count"] == 1
    assert letters == [open_one["reference_number"]]


def test_a_batch_begun_earlier_asks_again(admin_client, letters):
    batch = import_batch(admin_client, rows=3)
    first = ok(agree(admin_client, "POST", f"{url_of(batch)}?limit=1"))
    assert (first["sent_count"], first["remaining_count"]) == (1, 2)
    assert asked(admin_client.post(url_of(batch)))["title"].startswith("Mail 2 statements")
    # The screen goes on with exactly the letters that the first yes was about.
    assert asked(admin_client.post(url_of(batch, remaining=1)))["title"].startswith("Mail 2 statements")
    assert ok(admin_client.post(url_of(batch, remaining=2)))["sent_count"] == 2
    assert len(letters) == 3
