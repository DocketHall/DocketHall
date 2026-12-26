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
import { feeWithTotal } from '../../../core/money.js';
import { publicJson, startCheckout } from '../../../public/publicJson.js';
import type { FormEvent } from 'react';
import type { ReservationLookup } from '../types.js';

/** Looking up a reservation by number, and paying its fee. `busy` is shared with the request form. */
export function useReservationLookup(setBusy: (busy: boolean) => void) {
  const [resLookupNum, setResLookupNum] = useState('');
  const [resLookupRes, setResLookupRes] = useState<ReservationLookup | null>(null);
  const [resLookupErr, setResLookupErr] = useState('');
  const [resLookupBusy, setResLookupBusy] = useState(false);

  async function lookUp(e: FormEvent) {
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
      setResLookupErr((ex as Error).message);
    } finally {
      setResLookupBusy(false);
    }
  }

  async function payFee() {
    const found = resLookupRes!; // the button is under what was looked up
    if (!(await confirmPayment(`reservation ${found.reservation_number}`, feeWithTotal(found.fee_amount)))) return;
    setBusy(true);
    setResLookupErr('');
    try {
      await startCheckout('reservation', found.id, found.reservation_number);
    } catch (err) {
      setResLookupErr((err as Error).message);
      setBusy(false);
    }
  }

  return { resLookupNum, setResLookupNum, resLookupRes, resLookupErr, resLookupBusy, lookUp, payFee };
}
