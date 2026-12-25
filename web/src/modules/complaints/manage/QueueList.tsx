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

import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import Pagination from '../../../core/Pagination.jsx';
import { formatLocalDate } from '../../../core/api.js';
import { formatRelativeTime } from '../../../core/actionItemsUtils.js';
import { ComplaintStatusBadge } from '../constants.jsx';
import type { useManageLists } from './useManageLists.js';
import type { Complaint } from '../types.js';

/** The start of what was reported, enough to tell one complaint from another. */
function snippet(text: string) {
  const clean = (text || '').replace(/\s+/g, ' ').trim();
  if (!clean) return '—';
  return clean.length > 90 ? `${clean.slice(0, 89).trimEnd()}…` : clean;
}

export default function QueueList({ queue, pg, selected, openCase }: {
  queue: ReturnType<typeof useManageLists>['queue'];
  pg: ReturnType<typeof useManageLists>['pg'];
  selected: Complaint | null;
  openCase: (complaint: Complaint) => void;
}) {
  const loadAll = queue.reload;
  const items: Complaint[] = queue.items;
  return (
    <div className="card scroll-x" role="region" aria-label="Complaints queue" tabIndex={0}>
      {queue.error && <LoadError message={queue.error} onRetry={loadAll} />}
      {queue.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading complaints…" />
      ) : items.length === 0 ? !queue.error && (
        <EmptyState>No complaints match the current filters.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Complaints and code enforcement cases (scrollable)" tabIndex={0} className="scroll-x">
        <DataTable aria-label="Complaints and code enforcement cases">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">About</th>
              <th scope="col">Received</th>
              <th scope="col">Property</th>
              {!selected && <th scope="col">Ordinance</th>}
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {pg.pageItems.map((c: Complaint) => (
              <tr
                key={c.id}
                onClick={() => openCase(c)}
                style={{
                  cursor: 'pointer',
                  borderBottom: '1px solid var(--cd-gray-100)',
                  background: selected?.id === c.id ? 'var(--cd-blue-50)' : 'transparent',
                }}
              >
                <td className="strong nowrap">
                  <button type="button" className="link-btn" data-focus-key={`complaint-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); openCase(c); }}>
                    {c.complaint_number}
                  </button>
                </td>
                <td>{snippet(c.conduct_description)}</td>
                <td className="nowrap">
                  {formatLocalDate(c.created_at)}
                  <div className="muted small-text">{formatRelativeTime(c.created_at)}</div>
                </td>
                <td>{c.subject_property_address || '—'}</td>
                {!selected && <td>{c.ordinance_section || '—'}</td>}
                <td><ComplaintStatusBadge status={c.status} /></td>
              </tr>
            ))}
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
          more={queue}
        />
        </>
      )}
    </div>
  );
}
