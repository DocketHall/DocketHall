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

import { api } from '../../../../core/api.js';
import { useLoadedPages, useSettled } from '../../../../core/loaded.js';
import { usePagination } from '../../../../core/Pagination.jsx';
import { PAGE_SIZE } from './constants.js';
import type { Notice } from '../../types.js';
import type { useNoticesState } from './useNoticesState.js';
import type { StaffNoticeOut } from '../../../../core/apiTypes/index.js';

/** The server sends pages of its own size. */
const PAGES = { rowsOf: (rows: StaffNoticeOut[]) => rows, moreAfter: (rows: StaffNoticeOut[]) => rows.length >= PAGE_SIZE };

export function useNoticesList(state: ReturnType<typeof useNoticesState>) {
  const { catFilter, q } = state;
  const search = useSettled(q.trim(), 150);

  const params = new URLSearchParams();
  if (catFilter) params.set('category', catFilter);
  if (search) params.set('q', search);
  const pages = useLoadedPages(`/api/notices${params.size ? `?${params}` : ''}`, PAGES, (at) => api<StaffNoticeOut[]>(at), { keep: true });
  const list = { ...pages, loading: pages.asking, error: pages.error || pages.moreError };
  const items: Notice[] = list.items;
  const pg = usePagination(items, 25);

  return { list, pg, items };
}
