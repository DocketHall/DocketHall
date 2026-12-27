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
import { rowsFor } from '../../../core/filterChoices.js';
import type { FilterChoice } from '../../../core/filterChoices.js';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import type { AgendaCategory, AgendaSummary } from '../types.js';

interface Wanted {
  q: string;
  selectedBodies: string[];
  selectedCats: string[];
  dateFrom: string;
  dateTo: string;
}

const stageChoices = (categories: AgendaCategory[]): FilterChoice<AgendaSummary>[] => [
  { id: 'all', label: 'All' },
  { id: 'in_progress', label: 'In Progress', test: (a) => !isAgendaFinalized(a, categories) },
  { id: 'finalized', label: 'Finalized', test: (a) => isAgendaFinalized(a, categories) },
];

const inDates = (a: AgendaSummary, dateFrom: string, dateTo: string) => (
  (!dateFrom || (a.meeting_date && a.meeting_date >= dateFrom))
  && (!dateTo || (a.meeting_date && a.meeting_date <= dateTo))
);

const hasText = (a: AgendaSummary, q: string) => !q || (a.title || '').toLowerCase().includes(q) || (a.body || '').toLowerCase().includes(q);

function matches(a: AgendaSummary, { q, selectedBodies, selectedCats, dateFrom, dateTo }: Wanted) {
  if (!hasText(a, q)) return false;
  if (selectedBodies.length && !selectedBodies.includes(a.body || '')) return false;
  if (selectedCats.length && !selectedCats.includes(a.status || '')) return false;
  return Boolean(inDates(a, dateFrom, dateTo));
}

interface FilterSource {
  agendas: AgendaSummary[];
  bodies: string[];
  categories: AgendaCategory[];
}

/** The list's filters and the category sections of what matches them. */
export default function useAgendaFilters({ agendas, bodies, categories }: FilterSource) {
  const [stageFilter, setStageFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [selectedBodies, setSelectedBodies] = useState<string[]>([]);
  const [selectedCats, setSelectedCats] = useState<string[]>([]);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const bodyFilterChoices = useMemo(() => {
    const s = new Set<string>(bodies);
    for (const a of agendas) if (a.body) s.add(a.body);
    return Array.from(s);
  }, [bodies, agendas]);

  const catFilterChoices = useMemo(() => {
    const s = new Set(categories.map(c => c.name));
    for (const a of agendas) if (a.status) s.add(a.status);
    return Array.from(s);
  }, [categories, agendas]);

  const stages = useMemo(() => stageChoices(categories), [categories]);
  // What the other filters leave for the stages to count.
  const forStage = useMemo(() => {
    const wanted = { q: search.trim().toLowerCase(), selectedBodies, selectedCats, dateFrom, dateTo };
    return agendas.filter(a => matches(a, wanted));
  }, [agendas, search, selectedBodies, selectedCats, dateFrom, dateTo]);
  const filteredAgendas = useMemo(() => rowsFor(forStage, stages, stageFilter), [forStage, stages, stageFilter]);

  const groupedSections = useMemo(() => {
    const catNames = categories.map(c => c.name);
    const uncategorized = filteredAgendas.filter(a => !a.status || !catNames.includes(a.status));
    const res = categories.map(c => ({
      name: c.name,
      rows: filteredAgendas.filter(a => a.status === c.name),
    }));
    if (uncategorized.length) res.push({ name: 'Uncategorized', rows: uncategorized });
    return res;
  }, [categories, filteredAgendas]);

  const clearFilters = () => { setStageFilter('all'); setSearch(''); setSelectedBodies([]); setSelectedCats([]); setDateFrom(''); setDateTo(''); };

  return {
    stageFilter, setStageFilter, search, setSearch, selectedBodies, setSelectedBodies, selectedCats, setSelectedCats,
    dateFrom, setDateFrom, dateTo, setDateTo, clearFilters, bodyFilterChoices, catFilterChoices, groupedSections, stages, forStage,
  };
}
