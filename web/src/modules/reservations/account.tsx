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

import { formatDateOnly } from '../../core/api.js';
import { feeCents, hasPayableFee } from '../../core/money.js';
import AccountCard from './AccountCard.jsx';
import type { AccountReservation } from './types.js';

/** What this module adds to My Account. See core/myAccount/accountParts.js. */
export default {
  order: 30,
  feature: 'reservations',
  tiles: ({ counts }: { counts: Record<string, number> }) => [
    { label: 'Facility Bookings', value: counts.reservations, detail: 'By account email', tab: 'reservations' },
  ],
  tab: { id: 'reservations', label: 'Reservations', list: 'reservations', Card: AccountCard },
  links: () => [{ label: 'Reserve Facility / Program →', href: '/reserve' }],
  manages: 'facility reservations & programs',
  matches: 'facility reservations',
  shortcut: { label: 'Reserve & Rent', href: '/reserve' },
  unpaid: ({ reservations = [] }: { reservations?: AccountReservation[] }) => reservations
    .filter((r) => r.payment_status === 'unpaid' && ['approved', 'confirmed'].includes(r.status) && hasPayableFee(r.fee_amount))
    .map((r) => ({
      key: `reservation-${r.id}`,
      item_type: 'reservation',
      item_id: r.id,
      label: `Reservation ${r.reservation_number}`,
      detail: `${r.facility_name} on ${formatDateOnly(r.event_date)}`,
      reference_number: r.reservation_number,
      amount_cents: feeCents(r.fee_amount),
      view: { label: 'View Reservation', tab: 'reservations' },
    })),
};
