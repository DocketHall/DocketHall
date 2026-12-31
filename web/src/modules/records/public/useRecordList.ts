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

import { useCallback, useEffect, useState } from 'react';
import { notNeeded } from '../../../core/notNeeded.js';
import { publicFetch } from '../../../core/publicFetch.js';
import { usePagedList } from '../../../core/usePagedList.js';
import { CATEGORIES } from '../recordFields.js';
import type { PublicRecord } from '../types.js';
import type { PublicCompanionsOut, RecordFiltersOut, RecordOut } from '../../../core/apiTypes/index.js';

const RECORDS_PAGE_SIZE = 200;

/** What the list can be narrowed by: the categories and years that published records have. */
function useRecordFilterOptions() {
  const [options, setOptions] = useState<{ categories: string[]; years: string[] }>({ categories: CATEGORIES, years: [] });
  useEffect(() => {
    publicFetch<RecordFiltersOut>('/api/records/public/filters')
      .then((d: { categories?: string[]; years?: string[] } | null) => {
        if (d?.categories && d.years) setOptions({ categories: d.categories, years: d.years });
      })
      .catch(notNeeded('the usual categories still narrow the list'));
  }, []);
  return options;
}

/** Published records for the search, category and year. */
export function useRecordList({ q, category, year }: { q: string; category: string; year: string }) {
  const [updatingIds, setUpdatingIds] = useState(() => new Set<number>());

  useEffect(() => {
    publicFetch<PublicCompanionsOut>('/api/pdf/public/companions?source_type=record')
      .then((d: { updating?: { source_id: number }[] } | null) => setUpdatingIds(new Set((d?.updating || []).map((c) => Number(c.source_id)))))
      .catch(notNeeded('it only adds that a web version is being updated'));
  }, []);

  const loadPage = useCallback(async (offset: number): Promise<PublicRecord[]> => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (category) params.set('category', category);
    if (year) params.set('year', year);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const d = await publicFetch<RecordOut[]>(`/api/records/public${qs ? `?${qs}` : ''}`, { fallback: 'Public records could not be loaded.' });
    return Array.isArray(d) ? d : [];
  }, [q, category, year]);
  const list = usePagedList(loadPage, { pageSize: RECORDS_PAGE_SIZE, delay: q ? 200 : 0 });
  const items: PublicRecord[] = list.items;

  const { categories: categoryOptions, years: yearOptions } = useRecordFilterOptions();

  return { updatingIds, list, items, categoryOptions, yearOptions };
}
