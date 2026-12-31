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

import { useMemo, useState } from 'react';
import { publicFetch } from '../../../core/publicFetch.js';
import { listOf, useLoaded } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { hasEveryWord } from '../../../core/searchWords.js';
import type { AgendaOut, PublicCompanionsOut } from '../../../core/apiTypes/index.js';

const LIST_ERROR = 'Agendas could not be loaded.';
const loadPublished = (address: string) => fetchAllPages<AgendaOut>(address, {
  rowsOf: (answer: { items?: AgendaOut[] }) => answer.items || [],
  load: (url) => publicFetch(url, { fallback: LIST_ERROR }),
  firstPageBare: true,
});

const keyOf = (c: { source_type: string; source_id: number }) => `${c.source_type}:${c.source_id}`;

/** The published meetings, which have accessible versions, and the board, year and word filters over them. */
export function useAgendaList() {
  const list = useLoaded<AgendaOut[]>('rows', '/api/agendas/public', loadPublished, { fallback: LIST_ERROR });
  const agendas = listOf(list.data);
  const { data: companions } = usePublicApi<PublicCompanionsOut>('/api/pdf/public/companions?source_type=agenda_packet,agenda_minutes');
  const { companionKeys, updatingKeys, archivedEntries } = useMemo(() => ({
    companionKeys: new Set(companions?.items?.map(keyOf)),
    updatingKeys: new Set(companions?.updating?.map(keyOf)),
    archivedEntries: new Map(companions?.archived?.map((c) => [keyOf(c), c.url])),
  }), [companions]);
  const [q, setQ] = useState('');
  const [bodyFilter, setBodyFilter] = useState('');
  const [yearFilter, setYearFilter] = useState('');

  const bodyOptions = useMemo(() => {
    const set = new Set<string>();
    for (const a of agendas) {
      if (a.body) set.add(a.body);
    }
    return [...set].sort((a, b) => a.localeCompare(b));
  }, [agendas]);

  const yearOptions = useMemo(() => {
    const set = new Set<string>();
    for (const a of agendas) {
      const y = (a.meeting_date || '').slice(0, 4);
      if (/^\d{4}$/.test(y)) set.add(y);
    }
    return [...set].sort((a, b) => b.localeCompare(a));
  }, [agendas]);

  const filtered = useMemo(() => {
    return agendas.filter((a) => {
      if (bodyFilter && a.body !== bodyFilter) return false;
      if (yearFilter && !(a.meeting_date || '').startsWith(yearFilter)) return false;
      return hasEveryWord(q, a.title, a.body, a.meeting_date);
    });
  }, [agendas, q, bodyFilter, yearFilter]);

  return {
    companionKeys, updatingKeys, archivedEntries, loading: list.loading, loadErr: list.error, loadAgendas: list.reload, q, setQ, bodyFilter, setBodyFilter,
    yearFilter, setYearFilter, bodyOptions, yearOptions, filtered,
  };
}
