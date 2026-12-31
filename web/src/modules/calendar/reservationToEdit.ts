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

import type { EditingReservation } from './ReservationEditDialog.jsx';
import type { Reservation } from './types.js';
import { formatCents } from '../../core/money.js';

/** A reservation as its dialog opens: nothing decided and nothing written to the renter yet. */
export const reservationToEdit = (r: Reservation): EditingReservation => ({
  original: r,
  id: r.id,
  reservation_number: r.reservation_number,
  fee_cents: formatCents(r.fee_cents),
  deposit_cents: formatCents(r.deposit_cents),
  staff_notes: r.staff_notes || '',
  status: '',
  message_to_renter: '',
});
