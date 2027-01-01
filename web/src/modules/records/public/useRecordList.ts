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

import { useMemo } from 'react';
import { useSettled } from '../../../core/loaded.js';
import { usePublicApi, usePublicFeed } from '../../../core/usePublicApi.js';
import { CATEGORIES } from '../recordFields.js';
import type { PublicRecord } from '../types.js';
import type { PublicCompanionsOut, RecordFiltersOut, RecordOut } from '../../../core/apiTypes/index.js';

/** The server sends pages of 200. */
const RECORDS = { rowsOf: (rows: RecordOut[]) => rows, moreAfter: (rows: RecordOut[]) => rows.length >= 200 };
const USUAL: RecordFiltersOut = { categories: CATEGORIES, years: [] };

/** Published records for the search, category and year. */
export function useRecordList({ q, category, year }: { q: string; category: string; year: string }) {
  const search = useSettled(q.trim(), 200);
  const params = new URLSearchParams();
  if (search) params.set('q', search);
  if (category) params.set('category', category);
  if (year) params.set('year', year);
  const records = usePublicFeed<RecordOut[], PublicRecord>(
    `/api/records/public${params.size ? `?${params}` : ''}`, RECORDS, { keep: true, fallback: 'Public records could not be loaded.' },
  );
  const list = { ...records, loading: records.asking || search !== q.trim(), error: records.error || records.moreError };

  // The list is of use without either of these: the usual categories still narrow it, and it only does not say that a web version is being updated.
  const { data: filters = USUAL } = usePublicApi<RecordFiltersOut>('/api/records/public/filters');
  const { data: versions } = usePublicApi<PublicCompanionsOut>('/api/pdf/public/companions?source_type=record');
  const updatingIds = useMemo(() => new Set((versions?.updating || []).map((c) => Number(c.source_id))), [versions]);

  return { updatingIds, list, items: list.items, categoryOptions: filters.categories, yearOptions: filters.years };
}
