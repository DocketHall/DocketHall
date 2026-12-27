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

"""Links to the city's external payment page, filled in with what is owed.

In general, only the reference number and the amount go in the address so a payer's details stay out of
URLs, logs, and browser histories. Exception: CP Teller (`cpteller.com`) hosted portal URLs also receive
the payer's known contact and address fields so residents do not have to retype them.
"""
import urllib.parse


def _split_name(full_name: str) -> tuple[str, str]:
    parts = full_name.strip().split()
    if not parts:
        return "", ""
    return parts[0], " ".join(parts[1:])


def _set_if_present(params: dict[str, list[str]], key: str, value: object) -> None:
    text = str(value or "").strip()
    if text:
        params[key] = [text]


def build_external_payment_url(
    base_url: str,
    reference: str,
    cents: int,
    payer: dict | None = None,
) -> str:
    """The city's own payment page. CP Teller's page also takes the reference number, amount, and payer details."""
    raw = (base_url or "").strip()
    if not raw:
        return ""
    parsed = urllib.parse.urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not (host == "cpteller.com" or host.endswith(".cpteller.com")):
        return raw

    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    if reference:
        params["Account"] = [f"~{reference}"]
        params["Comments"] = [reference]
    if cents > 0:
        params["Amount"] = [f"{cents / 100:.2f}"]
    if payer:
        first = str(payer.get("first_name") or "").strip()
        last = str(payer.get("last_name") or "").strip()
        if not first and not last:
            first, last = _split_name(str(payer.get("name") or ""))
        _set_if_present(params, "FirstName", first)
        _set_if_present(params, "LastName", last)
        _set_if_present(params, "Address1", payer.get("address1"))
        _set_if_present(params, "Address2", payer.get("address2"))
        _set_if_present(params, "City", payer.get("city"))
        _set_if_present(params, "State", payer.get("state"))
        _set_if_present(params, "ZipCode", payer.get("zip_code"))
        _set_if_present(params, "Email", payer.get("email"))
        _set_if_present(params, "Phone", payer.get("phone"))
    new_query = urllib.parse.urlencode(params, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))
