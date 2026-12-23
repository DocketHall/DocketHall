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

import { formatDateOnly } from '../api.js';
import { OPEN_BILL_STATUSES, centsToAmount, remainingCents } from '../billPayments.js';
import { hasPayableFee } from '../money.js';

// The same rules checkout applies, so everything listed as unpaid can be paid.
const CLOSED_PERMIT_STATUSES = ['denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed'];

const permitItems = (data) => {
  const items = [];
  for (const p of (data.permits || [])) {
    if (p.payment_status === 'unpaid' && !CLOSED_PERMIT_STATUSES.includes(p.status) && hasPayableFee(p.fee_amount)) {
      items.push({
        key: `permit-${p.id}`,
        item_type: 'permit',
        item_id: p.id,
        label: `Permit ${p.permit_number}`,
        detail: `${p.permit_type_name}${p.property_address ? ` — ${p.property_address}` : ''}`,
        fee_amount: p.fee_amount,
      });
    }
  }
  return items;
};

const reservationItems = (data, rentalsOn) => {
  const items = [];
  for (const r of ((rentalsOn && data.reservations) || [])) {
    if (r.payment_status === 'unpaid' && ['approved', 'confirmed'].includes(r.status) && hasPayableFee(r.fee_amount)) {
      items.push({
        key: `reservation-${r.id}`,
        item_type: 'reservation',
        item_id: r.id,
        label: `Reservation ${r.reservation_number}`,
        detail: `${r.facility_name} on ${formatDateOnly(r.event_date)}`,
        fee_amount: r.fee_amount,
      });
    }
  }
  return items;
};

const billItems = (data) => {
  const items = [];
  for (const b of (data.bills || [])) {
    if (OPEN_BILL_STATUSES.includes(b.payment_status) && remainingCents(b) > 0) {
      items.push({
        key: `bill-${b.id}`,
        item_type: 'bill',
        item_id: b.id,
        bill_type: b.bill_type,
        reference_number: b.reference_number,
        label: `${b.bill_type.toUpperCase()} ${b.reference_number}`,
        detail: b.description || b.service_address || (b.account_number ? `Account ${b.account_number}` : ''),
        fee_amount: `$${centsToAmount(remainingCents(b))}`,
        service_address: b.service_address || '',
      });
    }
  }
  return items;
};

/** Everything on the account that checkout would take payment for. */
export function unpaidItemsOf(data, rentalsOn) {
  if (!data) return [];
  return [...permitItems(data), ...reservationItems(data, rentalsOn), ...billItems(data)];
}
