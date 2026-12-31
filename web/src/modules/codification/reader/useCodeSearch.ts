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
import { listOf, useSettled } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import { announce } from '../../../core/announce.js';
import { flattenTreeSections } from '../codeHelpers.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { CodeChapter, ViewMode } from '../types.js';
import { counted } from '../../../core/words.js';
import { hasEveryWord } from '../../../core/searchWords.js';
import type { CodeOut } from '../../../core/apiTypes/index.js';

/** What the code has for `q`: the last answer until the next one is here, and null when there is no search. */
export function useCodeSearch(q: string, setViewMode: Dispatch<SetStateAction<ViewMode>>) {
  const term = useSettled(q.trim(), 200);
  const found = usePublicApi<CodeOut>(term ? `/api/codification/public?q=${encodeURIComponent(term)}` : null, { keep: true });
  const answered = Boolean(term && found.data && !found.stale);
  // A new search does not begin with what an earlier one found.
  const [searching, setSearching] = useState(false);
  if (term ? answered && !searching : searching) setSearching(!searching);

  useEffect(() => {
    if (!term) setViewMode((prev) => (prev === 'search' ? 'overview' : prev));
    else if (answered) setViewMode('search');
  }, [term, answered, setViewMode]);

  return { searchResults: searching && found.data ? listOf(found.data.chapters) : null, searchFailed: Boolean(term && found.error) };
}

export function useSearchMatches(q: string, searchResults: CodeChapter[] | null) {
  const flatSearchHitsByChapter = useMemo(() => {
    if (!searchResults) return [];
    return searchResults.map((ch) => {
      const hits = flattenTreeSections(ch.sections || [], ch, []).filter((n) => n.matched !== false);
      return { chapter: ch, hits };
    }).filter((g) => g.hits.length > 0 || (q.trim() && hasEveryWord(q, g.chapter.code_prefix, g.chapter.title)));
  }, [searchResults, q]);

  const searchMatchCount = useMemo(
    () => flatSearchHitsByChapter.reduce((acc, g) => acc + g.hits.length, 0),
    [flatSearchHitsByChapter],
  );

  useEffect(() => {
    if (!q.trim() || searchResults === null) return;
    // The delay outlasts the search debounce, so typing is not read letter by letter.
    announce(counted(searchMatchCount, 'matching section'), { delay: 600, topic: 'results' });
  }, [q, searchResults, searchMatchCount]);

  return { flatSearchHitsByChapter, searchMatchCount };
}
