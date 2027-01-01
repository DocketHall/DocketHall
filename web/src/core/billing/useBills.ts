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

import { usePages } from '../useApi.js';
import { BILLS_PAGE_SIZE } from './constants.js';
import type { BillOut } from '../apiTypes/index.js';

/** What the ledger is narrowed by. */
export interface BillFilters {
  type: string;
  status: string;
  q: string;
}

/** The ledger's bills, newest first, fetched a page at a time. */
export function useBills({ type, status, q }: BillFilters) {
  const params = new URLSearchParams();
  if (type) params.set('bill_type', type);
  if (status) params.set('payment_status', status);
  if (q.trim()) params.set('q', q.trim());
  const query = params.size ? `?${params}` : '';
  return usePages<BillOut>(`/api/payments/bills${query}`, BILLS_PAGE_SIZE, { fallback: 'Failed to load bills' });
}

export type Bills = ReturnType<typeof useBills>;
