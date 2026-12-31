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

import { useCallback, useState } from 'react';
import { api } from '../../../core/api.js';
import { usePagination } from '../../../core/Pagination.jsx';
import { usePagedList } from '../../../core/usePagedList.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import type { Complaint, QueueStatsData, ReinspectionDue, WorkOrder } from '../types.js';
import type { ComplaintPageOut, ReinspectionQueueOut, StaffWorkOrderOut } from '../../../core/apiTypes/index.js';

const QUEUE_PAGE_SIZE = 500;
const EMPTY_STATS: QueueStatsData = { total: 0, open_count: 0, overdue_nov_count: 0, avg_resolution_days: null };

/** The queue with its totals, plus the work order and reinspection lists. */
export function useManageLists({ q, statusFilter, tab, managesCases }: {
  q: string; statusFilter: string; tab: string; managesCases: boolean;
}) {
  const [stats, setStats] = useState<QueueStatsData>(EMPTY_STATS);

  const loadQueuePage = useCallback(async (offset: number): Promise<Complaint[]> => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const data = await api<ComplaintPageOut>(`/api/complaints${qs ? `?${qs}` : ''}`);
    if (data.stats) setStats(data.stats);
    return data.items || [];
  }, [q, statusFilter]);
  const queue = usePagedList(loadQueuePage, { pageSize: QUEUE_PAGE_SIZE, delay: q ? 150 : 0, enabled: managesCases });
  const items: Complaint[] = queue.items;
  const pg = usePagination(items, 25);

  const loadWorkOrders = useCallback(async (): Promise<WorkOrder[]> => {
    const rows = await fetchAllPages<StaffWorkOrderOut>('/api/complaints/work-orders', { firstPageBare: true });
    return Array.isArray(rows) ? rows : [];
  }, []);
  // These two lists are always complete, so they never offer another page.
  const workOrders = usePagedList(loadWorkOrders, { pageSize: Infinity, enabled: tab === 'work_orders' });

  const loadReinspections = useCallback(async (): Promise<ReinspectionDue[]> => {
    const rows = await fetchAllPages<ReinspectionQueueOut>('/api/complaints/reinspections/queue', { firstPageBare: true });
    return Array.isArray(rows) ? rows : [];
  }, []);
  const reinspections = usePagedList(loadReinspections, { pageSize: Infinity, enabled: tab === 'reinspection' });

  return { stats, queue, pg, workOrders, reinspections };
}
