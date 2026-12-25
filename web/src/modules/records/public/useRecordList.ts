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

import { useCallback, useEffect, useMemo, useState } from 'react';
import { publicData } from '../../../core/publicRequest.js';
import { publicFetch } from '../../../core/publicFetch.js';
import { usePagedList } from '../../../core/usePagedList.js';
import type { RepositoryRecord } from '../types.js';

const RECORDS_PAGE_SIZE = 200;

/** Published records for the search and category, and the loaded ones narrowed to a year. */
export function useRecordList({ q, category, year }: { q: string; category: string; year: string }) {
  const [updatingIds, setUpdatingIds] = useState(() => new Set<number>());

  useEffect(() => {
    publicData('/api/pdf/public/companions?source_type=record', null)
      .then((d: { updating?: { source_id: number | string }[] } | null) => setUpdatingIds(new Set((d?.updating || []).map((c) => Number(c.source_id)))))
      .catch(() => {});
  }, []);

  const loadPage = useCallback(async (offset: number): Promise<RepositoryRecord[]> => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (category) params.set('category', category);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const d = await publicFetch(`/api/records/public${qs ? `?${qs}` : ''}`, { fallback: 'Public records could not be loaded.' });
    return Array.isArray(d) ? d : (d.items || []);
  }, [q, category]);
  const list = usePagedList(loadPage, { pageSize: RECORDS_PAGE_SIZE, delay: q ? 200 : 0 });
  const items: RepositoryRecord[] = list.items;

  const yearOptions = useMemo(() => {
    const set = new Set<string>();
    for (const r of items) {
      const y = (r.effective_date || r.created_at || '').slice(0, 4);
      if (/^\d{4}$/.test(y)) set.add(y);
    }
    return [...set].sort((a, b) => b.localeCompare(a));
  }, [items]);

  const visibleItems = useMemo(() => {
    if (!year) return items;
    return items.filter((r) => (r.effective_date || r.created_at || '').startsWith(year));
  }, [items, year]);

  return { updatingIds, list, items, yearOptions, visibleItems };
}
