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
import { usePages } from '../useApi.js';
import { BILLS_PAGE_SIZE } from './constants.js';
import type { BillOut } from '../apiTypes/index.js';

/** The ledger's bills, newest first, narrowed by the filters and fetched a page at a time. */
export function useBills(allTypes: string) {
  const [typeFilter, setTypeFilter] = useState(allTypes);
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');

  const params = new URLSearchParams();
  if (typeFilter) params.set('bill_type', typeFilter);
  if (statusFilter) params.set('payment_status', statusFilter);
  if (q.trim()) params.set('q', q.trim());
  const query = params.size ? `?${params}` : '';
  const pages = usePages<BillOut>(`/api/payments/bills${query}`, BILLS_PAGE_SIZE, { fallback: 'Failed to load bills' });

  return {
    bills: pages.items, loading: pages.loading, loadError: pages.error, retry: pages.reload,
    hasMore: pages.hasMore, loadingMore: pages.asking, moreError: pages.moreError, loadOlderBills: pages.loadMore,
    typeFilter, setTypeFilter, statusFilter, setStatusFilter, q, setQ,
  };
}
