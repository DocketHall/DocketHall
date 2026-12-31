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

import React, { useMemo } from 'react';
import FilterChips from '../../../core/FilterChips.jsx';
import MoreDetails from '../MoreDetails.jsx';
import { namesOf, NO_FILTER, stageChoices } from './agendaFilter.js';
import type { AgendaFilter } from './agendaFilter.js';
import type { AgendaCategory, AgendaSummary } from '../types.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

interface MultiFilterProps {
  label: string;
  /** What it says while nothing is chosen. */
  all: string;
  choices: string[];
  chosen: string[];
  onChange: (chosen: string[]) => void;
}

function MultiFilter({ label, all, choices, chosen, onChange }: MultiFilterProps) {
  return (
    <div className="field field-md">
      <label>{label}</label>
      <details
        className="multi-filter"
        onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
        onKeyDown={(e) => { if (e.key === 'Escape' && e.currentTarget.open) { e.currentTarget.open = false; e.currentTarget.querySelector('summary')?.focus(); } }}
      >
        <summary>
          <span>{chosen.length ? `${chosen.length} selected` : all}</span>
        </summary>
        <div className="multi-filter-menu">
          {choices.map((name) => (
            <label key={name}>
              <input
                type="checkbox"
                checked={chosen.includes(name)}
                onChange={(e) => onChange(e.target.checked ? [...chosen, name] : chosen.filter((x) => x !== name))}
              />
              <span>{name}</span>
            </label>
          ))}
        </div>
      </details>
    </div>
  );
}

interface AgendaFilterBarProps {
  agendas: AgendaSummary[];
  bodies: string[];
  categories: AgendaCategory[];
  filter: AgendaFilter;
  onFilter: (next: AgendaFilter) => void;
  /** The agendas that match all but the stage, which the stages count. */
  matched: AgendaSummary[];
}

export default function AgendaFilterBar({ agendas, bodies, categories, filter, onFilter, matched }: AgendaFilterBarProps) {
  const change = (part: Partial<AgendaFilter>) => onFilter({ ...filter, ...part });
  const bodyChoices = useMemo(() => namesOf(bodies, agendas.map((a) => a.body)), [bodies, agendas]);
  const categoryChoices = useMemo(() => namesOf(categories.map((c) => c.name), agendas.map((a) => a.status)), [categories, agendas]);
  const { from, to } = filter;
  return (
    <>
      <FilterChips label="Agenda status filter" className="actions gap-below" choices={stageChoices(categories)} rows={matched} value={filter.stage} onChange={(stage) => change({ stage })} />
      <div className="row gap-below">
        <div className="field field-md">
          <label htmlFor="filter-agenda-search">Search</label>
          <input id="filter-agenda-search" maxLength={SEARCH_LENGTH} type="search" placeholder="Filter by title…" value={filter.q} onChange={(e) => change({ q: e.target.value })} />
        </div>
      </div>
      <MoreDetails label="More filters" className="gap-below">
      <div className="row gap-above-sm">
        <MultiFilter label="Body" all="All Bodies" choices={bodyChoices} chosen={filter.bodies} onChange={(chosen) => change({ bodies: chosen })} />
        <MultiFilter label="Category" all="All Categories" choices={categoryChoices} chosen={filter.categories} onChange={(chosen) => change({ categories: chosen })} />
        <div className="field">
          <label htmlFor="filter-agenda-date-from">From Date</label>
          <input id="filter-agenda-date-from" type="date" value={from} onChange={(e) => change({ from: e.target.value })} />
        </div>
        <div className="field">
          <label htmlFor="filter-agenda-date-to">To Date</label>
          <input id="filter-agenda-date-to" type="date" value={to} onChange={(e) => change({ to: e.target.value })} />
        </div>
        <button type="button" className="btn sm" onClick={() => onFilter(NO_FILTER)}>Clear Filters</button>
      </div>
      </MoreDetails>
      {from && to && from > to && (
        <p role="status" className="box-pad box-warn gap-below">
          From Date is after To Date, so no agenda can match. Change one of them.
        </p>
      )}
    </>
  );
}
