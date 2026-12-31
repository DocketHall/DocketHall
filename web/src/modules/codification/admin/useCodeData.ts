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


import { useCallback, useEffect, useRef, useState } from 'react';
import { useAssistantChanges } from '../../../core/assistantChanges.js';
import { api } from '../../../core/api.js';
import { collectChapterSectionIds } from './bulkBatches.js';
import type { Dispatch, SetStateAction } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter } from '../types.js';
import type { CodeAdminOut } from '../../../core/apiTypes/index.js';

/**
 * The code's chapters and the search over them. After each load, the chapter choices and the
 * selection that name something no longer there are corrected through the setters passed in.
 */
interface CodeDataOptions {
  showToast: ShowToast;
  setNewSecChapId: Dispatch<SetStateAction<string>>;
  setBulkMoveChapId: Dispatch<SetStateAction<string>>;
  setSelectedIds: Dispatch<SetStateAction<Set<number>>>;
}

export type CodeData = ReturnType<typeof useCodeData>;

export function useCodeData({ showToast, setNewSecChapId, setBulkMoveChapId, setSelectedIds }: CodeDataOptions) {
  const [allChapters, setAllChapters] = useState<CodeChapter[]>([]);
  const [searchChapters, setSearchChapters] = useState<CodeChapter[] | null>(null); // null when there is no search
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const [search, setSearch] = useState('');

  // The search narrows only the table; every other list on the page uses the whole code
  const chapters = searchChapters ?? allChapters;
  const loadSeqRef = useRef(0);
  const searchSeqRef = useRef(0);

  const loadAll = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    try {
      const data = await api<CodeAdminOut>('/api/codification/admin?q=');
      if (seq !== loadSeqRef.current) return;
      const chaps: CodeChapter[] = Array.isArray(data.chapters) ? data.chapters : [];
      setAllChapters(chaps);
      setLoadErr('');
      setNewSecChapId(prev => (prev && chaps.some(c => String(c.id) === prev) ? prev : (chaps[0] ? String(chaps[0].id) : '')));
      setBulkMoveChapId(prev => (prev && chaps.some(c => String(c.id) === prev) ? prev : (chaps[0] ? String(chaps[0].id) : '')));
      const ids = new Set(chaps.flatMap(collectChapterSectionIds));
      setSelectedIds((prev) => (Array.from(prev).every((id) => ids.has(id)) ? prev : new Set(Array.from(prev).filter((id) => ids.has(id)))));
    } catch (err) {
      // api() rejects with an Error.
      if (seq === loadSeqRef.current) setLoadErr((err as Error).message || 'The City Code could not be loaded.');
    } finally {
      if (seq === loadSeqRef.current) setLoading(false);
    }
  }, [setNewSecChapId, setBulkMoveChapId, setSelectedIds]);

  const runSearch = useCallback(async () => {
    const seq = ++searchSeqRef.current;
    if (!search.trim()) {
      setSearchChapters(null);
      return;
    }
    try {
      const data = await api<CodeAdminOut>(`/api/codification/admin?q=${encodeURIComponent(search)}`);
      if (seq === searchSeqRef.current) setSearchChapters(Array.isArray(data.chapters) ? data.chapters : []);
    } catch (err) {
      if (seq === searchSeqRef.current) showToast((err as Error).message, 'error');
    }
  }, [search, showToast]);

  const loadCode = useCallback(() => Promise.all([loadAll(), runSearch()]), [loadAll, runSearch]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const t = setTimeout(runSearch, search ? 150 : 0);
    return () => clearTimeout(t);
  }, [runSearch, search]);

  useAssistantChanges(loadCode);

  return { allChapters, chapters, loading, loadErr, search, setSearch, loadCode };
}
