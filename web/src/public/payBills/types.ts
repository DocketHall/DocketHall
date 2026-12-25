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

import type { BillPayload } from '../../core/types.js';

/** A bill as the public lookup answers it (PublicBillOut in api/app/payments/models.py). */
export type PublicBill = BillPayload & {
  late_fee_applied?: boolean;
  dispute_status?: string;
  line_items?: { label?: string | null; amount?: string | number | null }[];
};
