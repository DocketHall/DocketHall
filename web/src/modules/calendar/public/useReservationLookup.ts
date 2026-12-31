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

import { startCheckout } from '../../../public/startCheckout.js';
import { useStatusLookup } from '../../../core/useStatusLookup.js';
import type { ReservationLookup } from '../types.js';
import type { ReservationLookupOut } from '../../../core/apiTypes/index.js';

/** Looking up a reservation by number, and paying its fee. `busy` is shared with the request form. */
export function useReservationLookup(setBusy: (busy: boolean) => void) {
  const lookup = useStatusLookup<ReservationLookupOut>('/api/calendar/reservations/public-lookup', 'reservation_number');

  async function payFee(found: ReservationLookup) {
    setBusy(true);
    lookup.setError(null);
    try {
      await startCheckout('reservation', found.id, found.reservation_number);
    } catch (err) {
      lookup.setError(err);
      setBusy(false);
    }
  }

  return { ...lookup, payFee };
}
