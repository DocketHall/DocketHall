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

"""Work in other modules that waits until a bill is paid."""
from ..registry.offers import PaidBills
from ..registry import find_offers
from ..db.rows import Conn, Row


def lock_before_payment(conn: Conn, bill_id: int) -> None:
    """Lock what goes on once this bill is paid, before the bill itself. Call it before anything that `go_on_if_paid` follows.

    Everybody locks in one order, so that two requests never each hold what the other needs: first the permit, then the
    utility account (`lock_utility_accounts`), then the bill. Revoking a permit waives its bill, so it takes the permit first too.
    """
    bill = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
    if bill:
        for waiting in find_offers(PaidBills):
            waiting.lock(conn, bill["reference_number"])


def go_on_if_paid(conn: Conn, bill: Row, *, actor: str) -> None:
    """Call it wherever money is recorded on a bill, once that is saved. Nothing here may ask a question: Stripe cannot answer."""
    if bill["payment_status"] == "paid":
        for waiting in find_offers(PaidBills):
            waiting.go_on(conn, bill["reference_number"], actor)
