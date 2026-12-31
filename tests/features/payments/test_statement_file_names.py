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


"""The name of a printed batch comes from the city's own spreadsheet, so it must be safe as a file name."""

import pytest

from tests.support.payments import set_on_bill, sql


@pytest.mark.parametrize(("batch", "name"), [
    ('a"; filename="evil.exe', "a_filename_evil.exe"), ("June 2026", "June_2026"), ("...", "batch"),
])
def test_a_batch_name_cannot_add_anything_to_the_answer(admin_client, batch, name):
    from urllib.parse import quote

    bill = sql("INSERT INTO municipal_bills (bill_type, reference_number, payer_name, amount_due_cents) "
               "VALUES ('utility', 'UTIL-1', 'Pat', 1000) RETURNING id")[0]
    set_on_bill(bill, batch_id=batch)
    res = admin_client.get(f"/api/utilities/batches/{quote(batch, safe='')}/statements.pdf")
    assert res.status_code == 200, res.text
    assert res.headers["content-disposition"] == f'inline; filename="Municipal Utility Billing statement, {name}.pdf"'
