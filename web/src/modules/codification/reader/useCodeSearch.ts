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

import { useEffect, useMemo, useState } from 'react';
import { announce } from '../../../core/announce.js';
import { publicRequest } from '../../../core/publicRequest.js';
import { flattenTreeSections } from '../codeHelpers.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { CodeChapter, ViewMode } from '../types.js';

export function useCodeSearch(q: string, setViewMode: Dispatch<SetStateAction<ViewMode>>) {
  const [searchResults, setSearchResults] = useState<CodeChapter[] | null>(null);
  const [searchFailed, setSearchFailed] = useState(false);

  // Debounced backend search when q changes
  useEffect(() => {
    const term = q.trim();
    if (!term) {
      setSearchResults(null);
      setSearchFailed(false);
      setViewMode((prev) => (prev === 'search' ? 'overview' : prev));
      return undefined;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      publicRequest(`/api/codification/public?q=${encodeURIComponent(term)}`, { signal: controller.signal })
        .then((r) => {
          if (!r.ok) throw new Error('City Code search failed');
          return r.json();
        })
        .then((d) => {
          const list = Array.isArray(d?.chapters) ? d.chapters : [];
          setSearchResults(list);
          setSearchFailed(false);
          setViewMode('search');
        })
        .catch(() => {
          if (!controller.signal.aborted) setSearchFailed(true);
        });
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, setViewMode]);

  return { searchResults, searchFailed };
}

export function useSearchMatches(q: string, searchResults: CodeChapter[] | null) {
  const flatSearchHitsByChapter = useMemo(() => {
    if (!searchResults) return [];
    return searchResults.map((ch) => {
      const hits = flattenTreeSections(ch.sections || [], ch, []).filter((n) => n.matched !== false);
      return { chapter: ch, hits };
    }).filter((g) => g.hits.length > 0 || (q.trim() && `${g.chapter.code_prefix} ${g.chapter.title}`.toLowerCase().includes(q.trim().toLowerCase())));
  }, [searchResults, q]);

  const searchMatchCount = useMemo(
    () => flatSearchHitsByChapter.reduce((acc, g) => acc + g.hits.length, 0),
    [flatSearchHitsByChapter],
  );

  useEffect(() => {
    if (!q.trim() || searchResults === null) return;
    // The delay outlasts the search debounce, so typing is not read letter by letter.
    announce(`${searchMatchCount} matching section${searchMatchCount === 1 ? '' : 's'}`, { delay: 600, topic: 'results' });
  }, [q, searchResults, searchMatchCount]);

  return { flatSearchHitsByChapter, searchMatchCount };
}
