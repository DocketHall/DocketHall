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
import { ComplaintStatusBadge } from '../constants.jsx';

export default function QueueList({ queue, pg, selected, openCase }) {
  const { items, reload: loadAll } = queue;
  return (
    <div className="card u-scroll-x" role="region" aria-label="Complaints queue" tabIndex={0}>
      {queue.error && <LoadError message={queue.error} onRetry={loadAll} />}
      {queue.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading complaints…" />
      ) : items.length === 0 ? !queue.error && (
        <EmptyState>No complaints match the current filters.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Complaints and code enforcement cases (scrollable)" tabIndex={0} className="u-scroll-x">
        <DataTable aria-label="Complaints and code enforcement cases" className="u-w-full u-border-collapse-collapse">
          <thead>
            <tr className="u-text-align-left u-border-bottom-1px-solid-slate-200">
              <th scope="col" className="u-p-p5rem-p5rem">#</th>
              {!selected && <th scope="col" className="u-p-p5rem-p5rem">Received</th>}
              <th scope="col" className="u-p-p5rem-p5rem">Property</th>
              {!selected && <th scope="col" className="u-p-p5rem-p5rem">Ordinance</th>}
              <th scope="col" className="u-p-p5rem-p5rem">Status</th>
            </tr>
          </thead>
          <tbody>
            {pg.pageItems.map((c) => (
              <tr
                key={c.id}
                onClick={() => openCase(c)}
                style={{
                  cursor: 'pointer',
                  borderBottom: '1px solid var(--cd-gray-100)',
                  background: selected?.id === c.id ? 'var(--cd-blue-50)' : 'transparent',
                }}
              >
                <td className="u-p-p5rem-p5rem u-white-space-nowrap u-fw-500">
                  <button type="button" className="link-btn" data-focus-key={`complaint-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); openCase(c); }}>
                    {c.complaint_number}
                  </button>
                </td>
                {!selected && <td className="u-p-p5rem-p5rem u-white-space-nowrap">{formatLocalDate(c.created_at)}</td>}
                <td className="u-p-p5rem-p5rem">{c.subject_property_address || '—'}</td>
                {!selected && <td className="u-p-p5rem-p5rem">{c.ordinance_section || '—'}</td>}
                <td className="u-p-p5rem-p5rem"><ComplaintStatusBadge status={c.status} /></td>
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
