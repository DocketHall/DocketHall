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

import { useMemo, useState } from 'react';
import { api } from '../../core/api.js';
import { usePagination } from '../../core/Pagination.jsx';
import { listOf, useLoadedPages, useSettled } from '../../core/loaded.js';
import { PAGE_SIZE, withCategories } from './recordFields.js';
import type { FoiaRequestOut, RecordPageOut } from '../../core/apiTypes/index.js';

/** The server sends pages of its own size. */
const RECORDS = { rowsOf: (page: RecordPageOut) => page.items, moreAfter: (page: RecordPageOut) => page.items.length >= PAGE_SIZE };
const REQUESTS = { rowsOf: (rows: FoiaRequestOut[]) => rows, moreAfter: (rows: FoiaRequestOut[]) => rows.length >= PAGE_SIZE };

/** The repository list with its filters and paging, and the FOIA list. */
export function useRecordLists(tab: string) {
  const [q, setQ] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [expiringOnly, setExpiringOnly] = useState(false);

  const search = useSettled(q.trim(), 150);
  const params = new URLSearchParams();
  if (search) params.set('q', search);
  if (categoryFilter) params.set('category', categoryFilter);
  if (statusFilter) params.set('status', statusFilter);
  if (expiringOnly) params.set('expiring_only', 'true');
  const records = useLoadedPages(`/api/records${params.size ? `?${params}` : ''}`, RECORDS, (at) => api<RecordPageOut>(at), { keep: true });
  const list = {
    ...records, loading: records.asking, error: records.error || records.moreError, loaded: records.first !== undefined,
    /** What is listed is what the server has now, not what it had when this page was last open. */
    current: !records.asking && !records.error,
  };
  const pg = usePagination(list.items, 25);

  const requests = useLoadedPages(tab === 'foia' ? '/api/records/requests' : null, REQUESTS, (at) => api<FoiaRequestOut[]>(at));
  const foiaList = { ...requests, loading: requests.asking, error: requests.error || requests.moreError };

  const expiringCount = records.first?.expiring_count || 0;
  const usedCategories = listOf(records.first?.categories);
  const categories = useMemo(() => withCategories(usedCategories), [usedCategories]);

  return {
    categories,
    filters: {
      expiringCount, q, setQ, categoryFilter, setCategoryFilter,
      statusFilter, setStatusFilter, expiringOnly, setExpiringOnly,
    },
    list,
    pg,
    foiaList,
  };
}
