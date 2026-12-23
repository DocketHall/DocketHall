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


"""An example for a city that has nothing yet."""

from ..civic_time import CITY_TODAY_SQL
from ..rows import Conn, returned_row


def add_sample(conn: Conn, username: str) -> dict[str, int]:
    """An unpaid utility bill."""
    if returned_row(conn.execute("SELECT COUNT(*) FROM municipal_bills"))[0]:
        return {"bills": 0}
    conn.execute(
        "INSERT INTO municipal_bills "
        "(reference_number, bill_type, account_number, payer_name, service_address, description, amount_due_cents, due_date, gl_account_code, created_by) "
        "VALUES ('UTIL-DEMO-01', 'utility', 'ACCT-DEMO-100', 'Sample Resident', '100 Main St', "
        "'Quarterly Water & Sewer Statement (Sample)', 6850, to_char(" + CITY_TODAY_SQL + " + 15, 'YYYY-MM-DD'), '601-43200', %s) "
        "ON CONFLICT (reference_number) DO NOTHING",
        (username,),
    )
    return {"bills": 1}
