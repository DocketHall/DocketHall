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
from ..offers import PaidBills
from ..registry import find_offers
from ..rows import Conn, Row


def go_on_if_paid(conn: Conn, bill: Row, *, actor: str) -> None:
    """Call it wherever money is recorded on a bill, once that is saved. Nothing here may ask a question: Stripe cannot answer."""
    if bill["payment_status"] == "paid":
        for waiting in find_offers(PaidBills):
            waiting.go_on(conn, bill["reference_number"], actor)
