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


import { useEffect, useState } from 'react';
import { listOf, useSettled } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeAdminOut } from '../../../core/apiTypes/index.js';

export type CodeData = ReturnType<typeof useCodeData>;

/** The code's chapters and the search over them. */
export function useCodeData(showToast: ShowToast) {
  const [search, setSearch] = useState('');
  const q = useSettled(search.trim(), 150);

  const all = useApi<CodeAdminOut>('/api/codification/admin?q=', { fallback: 'The City Code could not be loaded.' });
  // Without a search this is the same address, so nothing is asked twice.
  const found = useApi<CodeAdminOut>(`/api/codification/admin?q=${encodeURIComponent(q)}`, { keep: true });

  const searchErr = q ? found.error : '';
  useEffect(() => {
    if (searchErr) showToast(searchErr, 'error');
  }, [searchErr, showToast]);

  return {
    allChapters: listOf(all.data?.chapters),
    // The search narrows only the table; every other list on the page uses the whole code
    chapters: listOf((found.data ?? all.data)?.chapters),
    loading: all.loading, asking: all.asking, loadErr: all.error, retry: all.reload, search, setSearch,
  };
}
