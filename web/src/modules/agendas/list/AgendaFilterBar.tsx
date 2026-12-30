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

import React from 'react';
import FilterChips from '../../../core/FilterChips.jsx';
import MoreDetails from '../MoreDetails.jsx';
import type useAgendaFilters from './useAgendaFilters.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

interface AgendaFilterBarProps {
  filters: ReturnType<typeof useAgendaFilters>;
}

export default function AgendaFilterBar({ filters }: AgendaFilterBarProps) {
  const {
    stageFilter, setStageFilter, search, setSearch, selectedBodies, setSelectedBodies, selectedCats, setSelectedCats,
    dateFrom, setDateFrom, dateTo, setDateTo, clearFilters, bodyFilterChoices, catFilterChoices, stages, forStage,
  } = filters;
  return (
    <>
      <FilterChips label="Agenda status filter" className="actions gap-below" choices={stages} rows={forStage} value={stageFilter} onChange={setStageFilter} />
      <div className="row gap-below">
        <div className="field field-md">
          <label htmlFor="filter-agenda-search">Search</label>
          <input id="filter-agenda-search" maxLength={SEARCH_LENGTH} type="search" placeholder="Filter by title…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
      </div>
      <MoreDetails label="More filters" className="gap-below">
      <div className="row gap-above-sm">
        <div className="field field-md">
          <label>Body</label>
          <details
            className="multi-filter"
            onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
            onKeyDown={(e) => { if (e.key === 'Escape' && e.currentTarget.open) { e.currentTarget.open = false; e.currentTarget.querySelector('summary')?.focus(); } }}
          >
            <summary>
              <span>{selectedBodies.length ? `${selectedBodies.length} selected` : 'All Bodies'}</span>
            </summary>
            <div className="multi-filter-menu">
              {bodyFilterChoices.map(b => (
                <label key={b}>
                  <input
                    type="checkbox"
                    checked={selectedBodies.includes(b)}
                    onChange={(e) => { const { checked } = e.target; setSelectedBodies(prev => (checked ? [...prev, b] : prev.filter(x => x !== b))); }}
                  />
                  <span>{b}</span>
                </label>
              ))}
            </div>
          </details>
        </div>
        <div className="field field-md">
          <label>Category</label>
          <details
            className="multi-filter"
            onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
            onKeyDown={(e) => { if (e.key === 'Escape' && e.currentTarget.open) { e.currentTarget.open = false; e.currentTarget.querySelector('summary')?.focus(); } }}
          >
            <summary>
              <span>{selectedCats.length ? `${selectedCats.length} selected` : 'All Categories'}</span>
            </summary>
            <div className="multi-filter-menu">
              {catFilterChoices.map(c => (
                <label key={c}>
                  <input
                    type="checkbox"
                    checked={selectedCats.includes(c)}
                    onChange={(e) => { const { checked } = e.target; setSelectedCats(prev => (checked ? [...prev, c] : prev.filter(x => x !== c))); }}
                  />
                  <span>{c}</span>
                </label>
              ))}
            </div>
          </details>
        </div>
        <div className="field">
          <label htmlFor="filter-agenda-date-from">From Date</label>
          <input id="filter-agenda-date-from" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="filter-agenda-date-to">To Date</label>
          <input id="filter-agenda-date-to" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </div>
        <button
          type="button"
          className="btn sm"
          onClick={clearFilters}
        >
          Clear Filters
        </button>
      </div>
      </MoreDetails>
      {dateFrom && dateTo && dateFrom > dateTo && (
        <p role="status" className="box-pad box-warn gap-below">
          From Date is after To Date, so no agenda can match. Change one of them.
        </p>
      )}
    </>
  );
}
