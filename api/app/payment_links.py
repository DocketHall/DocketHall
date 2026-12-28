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

Only the reference number and the amount go in the address. Addresses are kept in logs and histories, so a
payer's name, street address, email and phone never do.
"""
import urllib.parse


def build_external_payment_url(base_url: str, reference: str, cents: int) -> str:
    """The city's own payment page. CP Teller's page also takes the reference number and the amount still owed."""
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
    new_query = urllib.parse.urlencode(params, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))
