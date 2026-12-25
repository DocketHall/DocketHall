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

import { useCallback, useEffect } from 'react';
import { api } from '../../../../core/api.js';
import { usePagination } from '../../../../core/Pagination.jsx';
import { usePagedList } from '../../../../core/usePagedList.js';
import { PAGE_SIZE } from './constants.js';
import type { Notice } from '../../types.js';
import type { useNoticesState } from './useNoticesState.js';

export function useNoticesList(state: ReturnType<typeof useNoticesState>) {
  const { catFilter, q } = state;
  const loadPage = useCallback(async (offset: number) => {
    const params = new URLSearchParams();
    if (catFilter) params.set('category', catFilter);
    if (q.trim()) params.set('q', q.trim());
    if (offset) params.set('offset', String(offset));
    const qs = params.toString() ? `?${params.toString()}` : '';
    const rows = await api(`/api/notices${qs}`);
    return Array.isArray(rows) ? rows : [];
  }, [catFilter, q]);
  const list = usePagedList(loadPage, { pageSize: PAGE_SIZE, delay: q ? 150 : 0 });
  const items: Notice[] = list.items;
  const { reload: loadItems } = list;
  const pg = usePagination(items, 25);

  useEffect(() => {
    const onAiAction = () => loadItems();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadItems]);

  return { loadPage, list, pg, items, loadItems };
}
