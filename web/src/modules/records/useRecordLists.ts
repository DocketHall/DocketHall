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

import { useCallback, useMemo, useState } from 'react';
import { api } from '../../core/api.js';
import { usePagination } from '../../core/Pagination.jsx';
import { usePagedList } from '../../core/usePagedList.js';
import { PAGE_SIZE, withCategories } from './recordFields.js';
import type { FoiaRequest, RepositoryRecord } from './types.js';
import type { FoiaRequestOut, RecordPageOut } from '../../core/apiTypes/index.js';

/** The repository list with its filters and paging, and the FOIA list. */
export function useRecordLists(tab: string) {
  const [expiringCount, setExpiringCount] = useState(0);
  const [usedCategories, setUsedCategories] = useState<string[]>([]);

  const [q, setQ] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [expiringOnly, setExpiringOnly] = useState(false);

  const loadPage = useCallback(async (offset: number): Promise<RepositoryRecord[]> => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (categoryFilter) params.set('category', categoryFilter);
    if (statusFilter) params.set('status', statusFilter);
    if (expiringOnly) params.set('expiring_only', 'true');
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const data = await api<RecordPageOut>(`/api/records${qs ? `?${qs}` : ''}`);
    setExpiringCount(data.expiring_count || 0);
    setUsedCategories(data.categories || []);
    return data.items || [];
  }, [q, categoryFilter, statusFilter, expiringOnly]);
  const list = usePagedList(loadPage, { pageSize: PAGE_SIZE, delay: q ? 150 : 0 });
  const { items } = list;
  const pg = usePagination(items, 25);

  const loadFoiaPage = useCallback(async (offset: number): Promise<FoiaRequest[]> => {
    const rows = await api<FoiaRequestOut[]>(`/api/records/requests${offset ? `?offset=${offset}` : ''}`);
    return Array.isArray(rows) ? rows : [];
  }, []);
  const foiaList = usePagedList(loadFoiaPage, { pageSize: PAGE_SIZE, enabled: tab === 'foia' });
  const { items: foiaItems, setItems: setFoiaItems, reload: loadFoia } = foiaList;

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
    foiaItems,
    setFoiaItems,
    loadFoia,
  };
}
