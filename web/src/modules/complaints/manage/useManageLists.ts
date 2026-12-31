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

import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { listOf, useLoaded, useLoadedPages, useSettled } from '../../../core/loaded.js';
import { usePagination } from '../../../core/Pagination.jsx';
import type { Complaint, QueueStatsData } from '../types.js';
import type { ComplaintPageOut, ReinspectionQueueOut, StaffWorkOrderOut } from '../../../core/apiTypes/index.js';

/** The server sends pages of 500. */
const QUEUE_PAGES = { rowsOf: (page: ComplaintPageOut) => page.items, moreAfter: (page: ComplaintPageOut) => page.items.length >= 500 };
/** Their first page is as long as the pages that fetchAllPages asks for. */
const WHOLE = { firstPageBare: true };
const EMPTY_STATS: QueueStatsData = { total: 0, open_count: 0, overdue_nov_count: 0, avg_resolution_days: null };

/** The queue with its totals, plus the work order and reinspection lists. */
export function useManageLists({ q, statusFilter, tab, managesCases }: {
  q: string; statusFilter: string; tab: string; managesCases: boolean;
}) {
  const search = useSettled(q.trim(), 150);
  const params = new URLSearchParams();
  if (search) params.set('q', search);
  if (statusFilter) params.set('status', statusFilter);
  const pages = useLoadedPages(
    managesCases ? `/api/complaints${params.size ? `?${params}` : ''}` : null, QUEUE_PAGES, (at) => api<ComplaintPageOut>(at), { keep: true },
  );
  const items: Complaint[] = pages.items;
  const queue = {
    ...pages, items, loading: pages.asking, error: pages.error || pages.moreError, loaded: pages.first !== undefined,
    /** What is listed is what the server has now, not what it had when this page was last open. */
    current: !pages.asking && !pages.error,
  };
  const pg = usePagination(items, 25);

  const workOrders = useLoaded('rows', tab === 'work_orders' ? '/api/complaints/work-orders' : null, (at) => fetchAllPages<StaffWorkOrderOut>(at, WHOLE));
  const reinspections = useLoaded('rows', tab === 'reinspection' ? '/api/complaints/reinspections/queue' : null, (at) => fetchAllPages<ReinspectionQueueOut>(at, WHOLE));

  return {
    stats: pages.first?.stats ?? EMPTY_STATS, queue, pg,
    workOrders: { ...workOrders, items: listOf(workOrders.data) }, reinspections: { ...reinspections, items: listOf(reinspections.data) },
  };
}
