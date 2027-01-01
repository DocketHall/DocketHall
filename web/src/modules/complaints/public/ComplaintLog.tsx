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
import StatusLookup from '../../../core/StatusLookup.jsx';
import { useStatusLookup } from '../../../core/useStatusLookup.js';
import ComplaintCard from './ComplaintCard.jsx';
import ComplaintDetail from './ComplaintDetail.jsx';
import type { PublicComplaint } from '../types.js';
import type { useComplaintLog } from './useComplaintLog.js';
import { wordChoices } from '../../../core/words.js';
import NotFoundNote from '../../../core/NotFoundNote.jsx';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';
import type { PublicComplaintOut } from '../../../core/apiTypes/index.js';

type LogState = ReturnType<typeof useComplaintLog>;
type ItemChange = (slug: string) => void;

/** What it finds opens beside the log. */
function ComplaintLookup({ log, onItemChange }: { log: LogState; onItemChange?: ItemChange }) {
  const lookup = useStatusLookup<PublicComplaintOut>('/api/complaints/public-lookup', 'number', (found) => {
    log.setSelected(found);
    onItemChange?.(found.complaint_number);
  });
  return (
    <>
      <StatusLookup
        className="ruled gap-below"
        lookup={lookup}
        label="Track complaint by number"
        hint="The number you were given when you filed it, such as CMP-2026-0001-1A2B3C4D."
      />
      {log.linkErr && <div className="error-msg gap-below" role="alert">{log.linkErr}</div>}
    </>
  );
}

function LogFilters({ log }: { log: LogState }) {
  const { q, setQ, statusFilter, setStatusFilter } = log;

  return (
    <div className="cluster gap-below">
      <input maxLength={SEARCH_LENGTH} aria-label="Search complaints" className="field-lg" placeholder="Search complaint #, property, ordinance, resolution…" value={q} onChange={(e) => setQ(e.target.value)} />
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
  function open(complaint: PublicComplaint | null) {
    setSelected(complaint);
    onItemChange?.(complaint ? complaint.complaint_number || String(complaint.id) : '');
  }

  return (
    <div className="card">
      <ComplaintLookup log={state} onItemChange={onItemChange} />
      {state.missing && <NotFoundNote what="complaint" hint="Check its number, or search the log." />}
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
