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
    sql("UPDATE utility_accounts SET previous_balance_cents = 90000")
    sql("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE utility_billing_settings SET utility_name = %s, tax_cert_county_name = %s", names["city"], names["county"])
    res = admin_client.get("/api/utilities/tax-certification.pdf")
    assert res.status_code == 200
    with fitz.open(stream=res.content, filetype="pdf") as doc:
        text = " ".join(" ".join(page.get_text() for page in doc).split())
    for name in names.values():
        assert name in text


def printed(monkeypatch):
    """What each PDF of the roll is given to typeset: its title and its page."""
    from app.modules.utilities import tax_certification

    made = []

    def render(title, body, **_):
        made.append((title, body))
        return b"%PDF-1.4\n%%EOF"

    monkeypatch.setattr(tax_certification, "render_pdf_ua", render)
    monkeypatch.setattr(tax_certification, "named_for_title", lambda _pdf, name: f'attachment; filename="{name}.pdf"')
    return made


def test_a_short_roll_is_one_file_with_no_parts(admin_client, monkeypatch):
    made = printed(monkeypatch)
    assert admin_client.get("/api/utilities/tax-certification.pdf?part=1").status_code == 200
    assert admin_client.get("/api/utilities/tax-certification.pdf?part=2").status_code == 404
    [(title, body)] = made
    assert "part" not in title.lower() and "Part 1 of" not in body


def test_a_roll_of_more_than_3000_accounts_is_printed_in_two_parts(admin_client, monkeypatch):
    made = printed(monkeypatch)
    sql("INSERT INTO utility_accounts (account_number, customer_name, service_address, parcel_id, previous_balance_cents) "
        "SELECT 'R-' || n, 'Pat', n || ' Elm St', 'PAR-' || n, 8000 FROM generate_series(1, 3001) n RETURNING id")
    assert admin_client.get("/api/utilities/tax-certification.pdf?part=2").status_code == 200
    assert "Part 2 of 2: accounts 3,001 to 3,001 of 3,001" in made[0][1]
