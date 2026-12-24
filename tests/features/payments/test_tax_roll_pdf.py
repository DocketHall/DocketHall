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


"""The list of unpaid utility accounts that goes to the county as a PDF."""

from tests.support.payments import ok, sql


def test_names_with_markup_are_printed_as_they_were_typed(admin_client):
    import fitz

    names = {"customer": "<b>Pat</b> & Sons", "city": "<i>Oakridge</i> Water", "county": "Elm <u>County</u>"}
    ok(admin_client.post("/api/utilities/accounts", json={
        "account_number": "A-1", "customer_name": names["customer"], "service_address": "1 Elm St", "parcel_id": "PAR-1"}), 201)
    sql("UPDATE utility_accounts SET previous_balance = 900")
    sql("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE utility_billing_settings SET utility_name = %s, tax_cert_county_name = %s", names["city"], names["county"])
    res = admin_client.get("/api/utilities/tax-certification.pdf")
    assert res.status_code == 200
    with fitz.open(stream=res.content, filetype="pdf") as doc:
        text = " ".join(" ".join(page.get_text() for page in doc).split())
    for name in names.values():
        assert name in text
