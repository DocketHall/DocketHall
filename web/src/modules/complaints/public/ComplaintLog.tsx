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
import { publicFetch } from '../../../core/publicFetch.js';
import ComplaintCard from './ComplaintCard.jsx';
import ComplaintDetail from './ComplaintDetail.jsx';
import type { FormEvent } from 'react';
import type { Complaint, Thrown } from '../types.js';
import type { useComplaintLog } from './useComplaintLog.js';
import { wordChoices } from '../../../core/words.js';

type LogState = ReturnType<typeof useComplaintLog>;
type ItemChange = (slug: string) => void;

function ComplaintLookup({ log, onItemChange }: { log: LogState; onItemChange?: ItemChange }) {
  const { trackErr, setTrackErr, setSelected } = log;

  async function lookUp(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setTrackErr('');
    // The cast names the form's own text box.
    const num = ((e.currentTarget.elements.namedItem('trackNum') as HTMLInputElement | null)?.value || '').trim();
    if (!num) return;
    try {
      const d = await publicFetch(`/api/complaints/public-lookup?number=${encodeURIComponent(num)}`, { fallback: 'Complaint not found' });
      setSelected(d);
      onItemChange?.(d.complaint_number);
    } catch (err) {
      setTrackErr((err as Thrown).message || 'Complaint not found');
    }
  }

  return (
    <>
      <form
        onSubmit={lookUp}
        className="cluster-center ruled gap-below"
      >
        <label htmlFor="pub-track-num" className="small-strong flush-top flush-bottom">Track complaint by number</label>
        <input id="pub-track-num" name="trackNum" aria-invalid={Boolean(trackErr) || undefined} aria-describedby={trackErr ? 'pub-track-err' : undefined} placeholder="e.g. CMP-2026-0001-1A2B3C4D" className="narrow" />
        <button type="submit" className="btn sm">Look Up</button>
      </form>
      {trackErr && <div id="pub-track-err" className="error-msg gap-below" role="alert">{trackErr}</div>}
    </>
  );
}

function LogFilters({ log }: { log: LogState }) {
  const { q, setQ, statusFilter, setStatusFilter } = log;

  return (
    <div className="cluster gap-below">
      <input aria-label="Search complaints" className="field-lg" placeholder="Search complaint #, property, ordinance, resolution…" value={q} onChange={(e) => setQ(e.target.value)} />
      <select aria-label="Filter complaints by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
        <option value="">All Statuses</option>
        {wordChoices('complaint_status').filter((s) => s.value !== 'submitted').map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
      </select>
    </div>
  );
}

export default function ComplaintLog({ state, onItemChange }: { state: LogState; onItemChange?: ItemChange }) {
  const { selected, setSelected, log, items, pg, detailHeadingRef } = state;

  /** Opens a complaint beside the log and in the address; null closes it. */
  function open(complaint: Complaint | null) {
    setSelected(complaint);
    onItemChange?.(complaint ? complaint.complaint_number || String(complaint.id) : '');
  }

  return (
    <div className="card">
      <ComplaintLookup log={state} onItemChange={onItemChange} />
      <LogFilters log={state} />
      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <div role="region" aria-label="Public complaint log" className="shrinkable">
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
              more={log}
            />
            </>
          )}
        </div>
        {selected && <ComplaintDetail complaint={selected} headingRef={detailHeadingRef} onClose={() => open(null)} />}
      </div>
    </div>
  );
}
