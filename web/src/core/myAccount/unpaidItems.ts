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

import { OPEN_BILL_STATUSES, remainingCents } from '../billPayments.js';
import { formatCents } from '../money.js';

import type { AccountPart } from '../componentTypes.js';
import type { AccountData, UnpaidItem } from './types.js';

const billItems = (data: AccountData): UnpaidItem[] => (data.bills || [])
  .filter((b) => OPEN_BILL_STATUSES.includes(b.payment_status) && remainingCents(b) > 0)
  .map((b) => ({
    key: `bill-${b.id}`,
    item_type: 'bill',
    item_id: b.id,
    bill_type: b.bill_type,
    reference_number: b.reference_number,
    label: `${b.bill_type.toUpperCase()} ${b.reference_number}`,
    detail: b.description || b.service_address || (b.account_number ? `Account ${b.account_number}` : ''),
    fee_amount: `${formatCents(remainingCents(b))}`,
    service_address: b.service_address || '',
    view: { label: 'View / Pay', href: b.reference_number ? `/pay?ref=${encodeURIComponent(b.reference_number)}` : '/pay' },
  }));

/** Everything on the account that checkout would take payment for. */
export function unpaidItemsOf(data: AccountData | null | undefined, parts: Pick<AccountPart, 'unpaid'>[]): UnpaidItem[] {
  if (!data) return [];
  return [...parts.flatMap((part) => part.unpaid?.(data) || []), ...billItems(data)];
}
