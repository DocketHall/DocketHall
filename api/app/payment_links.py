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

"""Links to the city's external payment page, filled in with what is owed."""
import re
import urllib.parse


def _fill_amount(params: dict, permit: dict) -> None:
    """The balance when fees were assessed, else the fee as typed, if it is one amount."""
    fee_raw = (permit.get("fee_amount") or "").strip()
    m_amt = re.match(r"^\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*$", fee_raw)
    if not m_amt:
        return
    summary = permit.get("fee_summary") or {}
    if not summary.get("fees_assessed_cents"):
        params["Amount"] = [m_amt.group(1).replace(",", "")]
        return
    balance = int(summary.get("balance_due_cents") or 0)
    if balance > 0:
        params["Amount"] = [f"{balance / 100:.2f}"]


def _fill_payer(params: dict, permit: dict) -> None:
    full_name = (permit.get("applicant_name") or "").strip()
    if full_name:
        parts = full_name.split(None, 1)
        params["FirstName"] = [parts[0]]
        if len(parts) > 1:
            params["LastName"] = [parts[1]]
    for name, column in (("Address1", "property_address"), ("Email", "applicant_email"), ("Phone", "applicant_phone")):
        value = (permit.get(column) or "").strip()
        if value:
            params[name] = [value]


def build_external_payment_url(base_url: str, permit: dict) -> str:
    """Build an external payment portal URL (with CP Teller query-string pre-fill when applicable)."""
    raw = (base_url or "").strip()
    if not raw:
        return ""
    parsed = urllib.parse.urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not (host == "cpteller.com" or host.endswith(".cpteller.com")):
        return raw

    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    pnum = (permit.get("permit_number") or "").strip()
    if pnum:
        params["Account"] = [f"~{pnum}"]
        params["Comments"] = [pnum]
    _fill_amount(params, permit)
    _fill_payer(params, permit)
    new_query = urllib.parse.urlencode(params, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))
