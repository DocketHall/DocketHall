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

/** The bill data the Pay Bills screen reads. */

import type { BillPayload, StaffBill } from '../../core/types.js';

/** A bill as the public lookup and a contest answer it (PublicBillOut in api/app/payments/models.py). */
export type PublicBill = Pick<BillPayload,
  'id' | 'reference_number' | 'bill_type' | 'account_number' | 'service_address' | 'amount_due'
  | 'due_date' | 'payment_status' | 'created_at' | 'amount_paid' | 'balance_due'>
  & Pick<StaffBill, 'description' | 'paid_at' | 'line_items' | 'late_fee_applied' | 'dispute_status'> & {
  /** Only in the answer to contesting it: no receipt was emailed. */
  receipt_held_back?: boolean;
  /** Only the details a customer may see. */
  statement_meta: Record<string, string | number | boolean | null>;
};
