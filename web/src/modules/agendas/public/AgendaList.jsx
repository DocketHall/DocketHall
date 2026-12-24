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

function AgendaFilters({ list, headingRef: listHeadingRef }) {
  const { bodyFilter, setBodyFilter, bodyOptions, yearFilter, setYearFilter, yearOptions, q, setQ } = list;

  return (
    <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-10px u-mb-100">
      <p ref={listHeadingRef} tabIndex={-1} className="muted u-m-0">
        Finalized meeting agendas, packets, and approved minutes.
      </p>
      <div className="u-display-flex u-gap-50 u-wrap-wrap u-items-center u-minw-0 u-maxw-100pct">
        <select aria-label="Filter by Board" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)} className="u-w-auto u-minw-0 u-maxw-100pct">
          <option value="">All Boards</option>
          {bodyOptions.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <select aria-label="Filter by Year" value={yearFilter} onChange={(e) => setYearFilter(e.target.value)} className="u-w-auto">
          <option value="">All Years</option>
          {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
        <input
          aria-label="Search meetings"
          className="u-maxw-240px"
          placeholder="Search meetings…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>
    </div>
  );
}

export default function AgendaList({ list, pg, view, headingRef }) {
  const { loading, loadErr, loadAgendas, filtered } = list;

  return (
    <>
      <AgendaFilters list={list} headingRef={headingRef} />
      {loading ? (
        <LoadingSkeleton variant="table" label="Loading agendas…" />
      ) : loadErr ? (
        <div role="alert">
          <p className="u-text-red-700 u-m-0-0-p5rem">{loadErr}</p>
          <button type="button" className="btn sm" onClick={loadAgendas}>Try Again</button>
        </div>
      ) : !filtered.length ? (
        <EmptyState role="status">No finalized agendas are currently published.</EmptyState>
      ) : (
        <>
          <p className="field-hint" aria-hidden="true">Links marked ↗ open in a new tab.</p>
          <div role="region" tabIndex={0} aria-label="Published meeting agendas and minutes" className="u-scroll-x">
            <DataTable>
              <caption className="sr-only">Published meeting agendas and minutes</caption>
              <thead>
                <tr><th scope="col">Meeting</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Documents</th></tr>
              </thead>
              <tbody>
                {pg.pageItems.map((a) => <AgendaRow key={a.id} a={a} view={view} />)}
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
