# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

import urllib.parse

from app.payments.payment_links import build_external_payment_url

CP_TELLER = "https://secure.cpteller.com/terminal/portal/?op=DEMO"


def _params(url: str) -> dict[str, str]:
    parsed = urllib.parse.urlsplit(url)
    return {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}


def test_cpteller_prefills_reference_amount_and_payer():
    url = build_external_payment_url(
        CP_TELLER,
        "PRM-2026-0050",
        15100,
        payer={
            "name": "Alex Jordan",
            "address1": "123 Main St",
            "city": "Birchwood",
            "state": "MN",
            "zip_code": "55110",
            "email": "alex@example.org",
            "phone": "651-555-0100",
        },
    )
    assert _params(url) == {
        "op": "DEMO",
        "Account": "~PRM-2026-0050",
        "Comments": "PRM-2026-0050",
        "Amount": "151.00",
        "FirstName": "Alex",
        "LastName": "Jordan",
        "Address1": "123 Main St",
        "City": "Birchwood",
        "State": "MN",
        "ZipCode": "55110",
        "Email": "alex@example.org",
        "Phone": "651-555-0100",
    }


def test_non_cpteller_url_is_unchanged():
    base = "https://pay.example.org/checkout"
    assert build_external_payment_url(base, "PRM-2026-0050", 15100, payer={"name": "Alex Jordan", "email": "a@b.c"}) == base
