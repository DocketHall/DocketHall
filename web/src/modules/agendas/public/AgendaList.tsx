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
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import DataTable from '../../../core/DataTable.jsx';
import Pagination from '../../../core/Pagination.jsx';
import AgendaRow from './AgendaRow.jsx';
import type { RefObject } from 'react';
import type { AgendaSummary } from '../types.js';
import type { usePagination } from '../../../core/Pagination.jsx';
import type { useAgendaList } from './useAgendaList.js';
import type { AgendaView } from './AgendaRow.jsx';

interface AgendaFiltersProps {
  list: ReturnType<typeof useAgendaList>;
  headingRef: RefObject<HTMLParagraphElement | null>;
}

function AgendaFilters({ list, headingRef: listHeadingRef }: AgendaFiltersProps) {
  const { bodyFilter, setBodyFilter, bodyOptions, yearFilter, setYearFilter, yearOptions, q, setQ } = list;

  return (
    <div className="between gap-below">
      <p ref={listHeadingRef} tabIndex={-1} className="muted flush">
        Finalized meeting agendas, packets, and approved minutes.
      </p>
      <div className="cluster-center shrinkable">
        <select aria-label="Filter by Board" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)} className="fit-width">
          <option value="">All Boards</option>
          {bodyOptions.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <select aria-label="Filter by Year" value={yearFilter} onChange={(e) => setYearFilter(e.target.value)} className="fit-width">
          <option value="">All Years</option>
          {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
        <input
          aria-label="Search meetings"
          className="excerpt"
          placeholder="Search meetings…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>
    </div>
  );
}

interface AgendaListProps {
  list: ReturnType<typeof useAgendaList>;
  pg: ReturnType<typeof usePagination<AgendaSummary>>;
  view: AgendaView;
  headingRef: RefObject<HTMLParagraphElement | null>;
}

export default function AgendaList({ list, pg, view, headingRef }: AgendaListProps) {
  const { loading, loadErr, loadAgendas, filtered } = list;

  return (
    <>
      <AgendaFilters list={list} headingRef={headingRef} />
      {loading ? (
        <LoadingSkeleton variant="table" label="Loading agendas…" />
      ) : loadErr ? (
        <div role="alert">
          <p className="text-error flush-top gap-below-sm">{loadErr}</p>
          <button type="button" className="btn sm" onClick={loadAgendas}>Try Again</button>
        </div>
      ) : !filtered.length ? (
        <EmptyState role="status">No finalized agendas are currently published.</EmptyState>
      ) : (
        <>
          <p className="field-hint" aria-hidden="true">Links marked ↗ open in a new tab.</p>
          <div role="region" tabIndex={0} aria-label="Published meeting agendas and minutes" className="scroll-x">
            <DataTable>
              <caption className="sr-only">Published meeting agendas and minutes</caption>
              <thead>
                <tr><th scope="col">Meeting</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Documents</th></tr>
              </thead>
              <tbody>
                {pg.pageItems.map((a: AgendaSummary) => <AgendaRow key={a.id} a={a} view={view} />)}
              </tbody>
            </DataTable>
          </div>
          <Pagination
            page={pg.page}
            totalPages={pg.totalPages}
            totalItems={pg.totalItems}
            pageSize={pg.pageSize}
            onPageChange={pg.setPage}
            onPageSizeChange={pg.setPageSize}
          />
        </>
      )}
    </>
  );
}
