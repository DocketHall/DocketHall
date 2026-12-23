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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import LoadError from '../../core/LoadError.jsx';
import Pagination from '../../core/Pagination.jsx';
import { LoadMore } from '../../modules/records/shared/ListStatus.jsx';
import { publicFetch } from '../../modules/records/shared/publicFetch.js';
import { COMPLAINT_STATUSES } from '../../modules/complaints/constants.jsx';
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
        style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginBottom: '.85rem', paddingBottom: '.75rem', borderBottom: '1px solid var(--cd-gray-200)' }}
      >
        <label htmlFor="pub-track-num" style={{ fontSize: '.9rem', fontWeight: 700, margin: 0 }}>Track complaint by number</label>
        <input id="pub-track-num" name="trackNum" aria-invalid={Boolean(trackErr) || undefined} aria-describedby={trackErr ? 'pub-track-err' : undefined} placeholder="e.g. CMP-2026-0001" style={{ maxWidth: 200 }} />
        <button type="submit" className="btn sm">Look Up</button>
      </form>
      {trackErr && <div id="pub-track-err" className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>{trackErr}</div>}
    </>
  );
}

function LogFilters({ log }) {
  const { q, setQ, statusFilter, setStatusFilter } = log;

  return (
    <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: '1rem' }}>
      <input aria-label="Search complaints" style={{ flex: '1 1 200px', minWidth: 0, maxWidth: '100%' }} placeholder="Search complaint #, property, ordinance, resolution…" value={q} onChange={(e) => setQ(e.target.value)} />
      <select aria-label="Filter complaints by status" style={{ maxWidth: '100%' }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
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
        <div role="region" aria-label="Public complaint log" style={{ minWidth: 0 }}>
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
