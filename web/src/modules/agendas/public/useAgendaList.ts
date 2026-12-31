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

/** Every published meeting. */
export function useAgendaList() {
  const { data, loading, error, reload } = useLoaded<AgendaOut[]>('rows', '/api/agendas/public', loadPublished, { fallback: LIST_ERROR });
  return { agendas: listOf(data), loading, error, reload };
}

/** The accessible versions of packets and minutes, each by a key such as "agenda_packet:7". */
export interface Companions {
  ready: Set<string>;
  updating: Set<string>;
  /** The address of an archived document in the document archive. */
  archived: Map<string, string>;
}

export function useCompanions(): Companions {
  const { data } = usePublicApi<PublicCompanionsOut>('/api/pdf/public/companions?source_type=agenda_packet,agenda_minutes');
  return useMemo(() => ({
    ready: new Set(data?.items?.map(keyOf)),
    updating: new Set(data?.updating?.map(keyOf)),
    archived: new Map(data?.archived?.map((c) => [keyOf(c), c.url])),
  }), [data]);
}

export interface MeetingFilter {
  q: string;
  body: string;
  year: string;
}

export const NO_FILTER: MeetingFilter = { q: '', body: '', year: '' };

export const filterMeetings = (agendas: AgendaOut[], { q, body, year }: MeetingFilter) => agendas.filter((a) => (
  (!body || a.body === body) && (a.meeting_date || '').startsWith(year) && hasEveryWord(q, a.title, a.body, a.meeting_date)
));

/** The boards and the years to choose from, the latest year first. */
export function filterOptions(agendas: AgendaOut[]) {
  const bodies = new Set(agendas.map((a) => a.body).filter((body): body is string => Boolean(body)));
  const years = new Set(agendas.map((a) => (a.meeting_date || '').slice(0, 4)).filter((year) => /^\d{4}$/.test(year)));
  return {
    bodies: [...bodies].sort((a, b) => a.localeCompare(b)),
    years: [...years].sort((a, b) => b.localeCompare(a)),
  };
}
