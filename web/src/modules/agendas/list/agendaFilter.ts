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

import { rowsFor } from '../../../core/filterChoices.js';
import type { FilterChoice } from '../../../core/filterChoices.js';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import type { AgendaCategory, AgendaSummary } from '../types.js';
import { hasEveryWord } from '../../../core/searchWords.js';

/** What the agenda list is narrowed to. An empty list or text leaves everything in. */
export interface AgendaFilter {
  stage: string;
  q: string;
  bodies: string[];
  categories: string[];
  from: string;
  to: string;
}

export const NO_FILTER: AgendaFilter = { stage: 'all', q: '', bodies: [], categories: [], from: '', to: '' };

export const stageChoices = (categories: AgendaCategory[]): FilterChoice<AgendaSummary>[] => [
  { id: 'all', label: 'All' },
  { id: 'in_progress', label: 'In Progress', test: (a) => !isAgendaFinalized(a, categories) },
  { id: 'finalized', label: 'Published', test: (a) => isAgendaFinalized(a, categories) },
];

const inDates = (a: AgendaSummary, from: string, to: string) => (
  (!from || (a.meeting_date && a.meeting_date >= from)) && (!to || (a.meeting_date && a.meeting_date <= to))
);

/** What every filter but the stage leaves, for the stages to count. */
export const matching = (agendas: AgendaSummary[], { q, bodies, categories, from, to }: AgendaFilter) => agendas.filter((a) => (
  hasEveryWord(q, a.title, a.body)
  && (!bodies.length || bodies.includes(a.body || ''))
  && (!categories.length || categories.includes(a.status || ''))
  && inDates(a, from, to)
));

/** The agendas of the chosen stage under their categories. Those of no known category come last. */
export function sectionsOf(matched: AgendaSummary[], stage: string, categories: AgendaCategory[]) {
  const rows = rowsFor(matched, stageChoices(categories), stage);
  const names = categories.map((c) => c.name);
  const others = rows.filter((a) => !a.status || !names.includes(a.status));
  const sections = names.map((name) => ({ name, rows: rows.filter((a) => a.status === name) }));
  return others.length ? [...sections, { name: 'Uncategorized', rows: others }] : sections;
}

/** Every name of the settings and of the agendas, once. */
export const namesOf = (configured: string[], used: (string | null | undefined)[]) => (
  [...new Set([...configured, ...used.filter((name): name is string => Boolean(name))])]
);
