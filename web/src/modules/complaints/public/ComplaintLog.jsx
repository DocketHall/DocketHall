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
import LoadError from '../../../core/LoadError.jsx';
import Pagination from '../../../core/Pagination.jsx';
import { LoadMore } from '../../../core/LoadMore.jsx';
import { publicFetch } from '../../../core/publicFetch.js';
import { COMPLAINT_STATUSES } from '../constants.jsx';
import ComplaintCard from './ComplaintCard.jsx';
import ComplaintDetail from './ComplaintDetail.jsx';

function ComplaintLookup({ log, onItemChange }) {
  const { trackErr, setTrackErr, setSelected } = log;

  async function lookUp(e) {
    e.preventDefault();
    setTrackErr('');
    const num = (/** @type {HTMLInputElement | null} */ (e.currentTarget.elements.namedItem('trackNum'))?.value || '').trim();
    if (!num) return;
    try {
      const d = await publicFetch(`/api/complaints/public-lookup?number=${encodeURIComponent(num)}`, { fallback: 'Complaint not found' });
      setSelected(d);
      onItemChange?.(d.complaint_number);
    } catch (err) {
      setTrackErr(err.message || 'Complaint not found');
    }
  }

  return (
    <>
      <form
        onSubmit={lookUp}
        className="u-display-flex u-gap-8px u-wrap-wrap u-items-center u-mb-85 u-pb-75 u-border-bottom-1px-solid-gray-200"
      >
        <label htmlFor="pub-track-num" className="u-fs-90 u-fw-700 u-m-0">Track complaint by number</label>
        <input id="pub-track-num" name="trackNum" aria-invalid={Boolean(trackErr) || undefined} aria-describedby={trackErr ? 'pub-track-err' : undefined} placeholder="e.g. CMP-2026-0001-1A2B3C4D" className="u-maxw-200px" />
        <button type="submit" className="btn sm">Look Up</button>
      </form>
      {trackErr && <div id="pub-track-err" className="error-msg u-mb-75" role="alert">{trackErr}</div>}
    </>
  );
}

function LogFilters({ log }) {
  const { q, setQ, statusFilter, setStatusFilter } = log;

  return (
    <div className="u-display-flex u-gap-10px u-wrap-wrap u-mb-100">
      <input aria-label="Search complaints" className="u-flex-1-1-200px u-minw-0 u-maxw-100pct" placeholder="Search complaint #, property, ordinance, resolution…" value={q} onChange={(e) => setQ(e.target.value)} />
      <select aria-label="Filter complaints by status" className="u-maxw-100pct" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
        <option value="">All Statuses</option>
        {COMPLAINT_STATUSES.filter((s) => s.value !== 'submitted').map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
      </select>
    </div>
  );
}

export default function ComplaintLog({ state, onItemChange }) {
  const { selected, setSelected, log, items, pg, detailHeadingRef } = state;

  /** Opens a complaint beside the log and in the address; null closes it. */
  function open(complaint) {
    setSelected(complaint);
    onItemChange?.(complaint ? complaint.complaint_number || String(complaint.id) : '');
  }

  return (
    <div className="card">
      <ComplaintLookup log={state} onItemChange={onItemChange} />
      <LogFilters log={state} />
      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <div role="region" aria-label="Public complaint log" className="u-minw-0">
          {log.error && <LoadError message={log.error} onRetry={log.reload} />}
          {log.loading && !items.length ? (
            <LoadingSkeleton variant="table" label="Loading complaint log…" />
          ) : !items.length ? !log.error && (
            <EmptyState role="status">No complaints in the public log match your filters.</EmptyState>
          ) : (
            <>
            <div className="card-grid-auto">
              {pg.pageItems.map((c) => <ComplaintCard key={c.id} c={c} isSel={selected?.id === c.id} onOpen={open} />)}
            </div>
            <Pagination
              page={pg.page}
              totalPages={pg.totalPages}
              totalItems={pg.totalItems}
              pageSize={pg.pageSize}
              onPageChange={pg.setPage}
              onPageSizeChange={pg.setPageSize}
            />
            <LoadMore list={log} noun="complaints" />
            </>
          )}
        </div>
        {selected && <ComplaintDetail complaint={selected} headingRef={detailHeadingRef} onClose={() => open(null)} />}
      </div>
    </div>
  );
}
