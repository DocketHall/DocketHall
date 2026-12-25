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
import { publicData, publicRequest } from '../../../core/publicRequest.js';
import { buildSectionMap, extractSubsectionsForToc, flattenTreeSections } from '../codeHelpers.jsx';
import type { CodeChapter, SubsectionEntry, TreeSection } from '../types.js';

/** The sections that have a web version, and those whose PDF is archived. */
export function useCompanionIds() {
  const [archivedEntries, setArchivedEntries] = useState(() => new Map<number, string>());
  const [companionIds, setCompanionIds] = useState(() => new Set<number>());

  useEffect(() => {
    const qs = new URLSearchParams({ source_type: 'codification' }).toString();
    publicData(`/api/pdf/public/companions?${qs}`, { items: [] })
      .then((d) => {
        const ids = (list?: { source_id: number | string }[]) => new Set((list || []).map((c) => Number(c.source_id)));
        setCompanionIds(ids(d.items));
        setArchivedEntries(new Map((d.archived || []).map((c: { source_id: number | string; url: string }) => [Number(c.source_id), c.url])));
      })
      .catch(() => setCompanionIds(new Set()));
  }, []);

  return { companionIds, archivedEntries };
}

/** Flatten recursive tree into lookup maps & linear Prev/Next list */
function indexChapters(fullChapters: CodeChapter[]) {
  const secMap = buildSectionMap(fullChapters);
  const ordered: TreeSection[] = [];
  const chapMap = new Map<number, CodeChapter>();
  const idMap = new Map<number, TreeSection>();
  let count = 0;
  for (const ch of fullChapters) {
    chapMap.set(ch.id, ch);
    const flat = flattenTreeSections(ch.sections || [], ch, []);
    for (const enriched of flat) {
      count += 1;
      idMap.set(enriched.id, enriched);
      const hasKids = (enriched.children || []).length > 0;
      if (!hasKids || (enriched.body || '').trim() || (enriched.summary || '').trim()) {
        ordered.push(enriched);
      }
    }
  }
  return {
    allSectionsMap: secMap,
    orderedReadableSections: ordered,
    chapterById: chapMap,
    sectionById: idMap,
    totalNodeCount: count,
  };
}

export function useCodeTree() {
  const [fullChapters, setFullChapters] = useState<CodeChapter[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);

  const loadCode = useCallback(async () => {
    setLoading(true);
    setLoadFailed(false);
    try {
      const r = await publicRequest('/api/codification/public');
      if (!r.ok) throw new Error('City Code request failed');
      const data = await r.json();
      setFullChapters(Array.isArray(data?.chapters) ? data.chapters : []);
    } catch {
      setLoadFailed(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCode();
  }, [loadCode]);

  const index = useMemo(() => indexChapters(fullChapters), [fullChapters]);
  const { sectionById } = index;

  const subsectionTocCache = useMemo(() => {
    const cache = new Map<number, SubsectionEntry[]>();
    for (const [id, sec] of sectionById.entries()) {
      if (!(sec.children || []).length) {
        cache.set(id, extractSubsectionsForToc(sec));
      }
    }
    return cache;
  }, [sectionById]);

  return { fullChapters, loading, loadFailed, loadCode, subsectionTocCache, ...index };
}
