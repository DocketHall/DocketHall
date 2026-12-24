/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { useState } from 'react';
import { confirmPayment } from '../../../core/billPayments.js';
import { publicJson, startCheckout } from '../../../public/publicJson.js';

/** Looking up a reservation by number, and paying its fee. `busy` is shared with the request form. */
export function useReservationLookup(setBusy) {
  const [resLookupNum, setResLookupNum] = useState('');
  const [resLookupRes, setResLookupRes] = useState(null);
  const [resLookupErr, setResLookupErr] = useState('');
  const [resLookupBusy, setResLookupBusy] = useState(false);

  async function lookUp(e) {
    e.preventDefault();
    setResLookupErr('');
    setResLookupRes(null);
    setResLookupBusy(true);
    try {
      setResLookupRes(await publicJson(
        `/api/calendar/reservations/public-lookup?reservation_number=${encodeURIComponent(resLookupNum.trim())}`,
        {},
        'Reservation not found',
      ));
    } catch (ex) {
      setResLookupErr(ex.message);
    } finally {
      setResLookupBusy(false);
    }
  }

  async function payFee() {
    if (!(await confirmPayment(`reservation ${resLookupRes.reservation_number}`, resLookupRes.fee_amount))) return;
    setBusy(true);
    setResLookupErr('');
    try {
      await startCheckout('reservation', resLookupRes.id, resLookupRes.reservation_number);
    } catch (err) {
      setResLookupErr(err.message);
      setBusy(false);
    }
  }

  return { resLookupNum, setResLookupNum, resLookupRes, resLookupErr, resLookupBusy, lookUp, payFee };
}
