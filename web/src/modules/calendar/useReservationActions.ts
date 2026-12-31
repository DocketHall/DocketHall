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
import type { ShowToast } from '../../core/toast.jsx';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { withTold } from '../../core/mailStatus.js';
import { holdFocus } from '../../core/holdFocus.js';
import type { Reservation, ReservationChange } from './types.js';
import type { ReservationOut } from '../../core/apiTypes/index.js';

/** Change a reservation in place, one at a time. */
export function useReservationActions(showToast: ShowToast) {
  const [busyResId, setBusyResId] = useState<number | null>(null);

  async function patchReservation(r: Reservation, patch: ReservationChange, message: string) {
    if (busyResId) return;
    const restore = holdFocus();
    setBusyResId(r.id);
    try {
      const saved = await api<ReservationOut>(`/api/calendar/reservations/${r.id}`, { method: 'PATCH', body: JSON.stringify(patch) });
      showToast(withTold(message, saved), 'ok');
      await refresh('/api/calendar');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusyResId(null);
      restore();
    }
  }

  return { busyResId, patchReservation };
}
