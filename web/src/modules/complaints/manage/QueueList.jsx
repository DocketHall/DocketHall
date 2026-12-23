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
import { LoadMore } from '../../records/shared/ListStatus.jsx';
import { ComplaintStatusBadge } from '../constants.jsx';

export default function QueueList({ queue, pg, selected, openCase }) {
  const { items, reload: loadAll } = queue;
  return (
    <div className="card" role="region" aria-label="Complaints queue" tabIndex={0} style={{ overflowX: 'auto' }}>
      {queue.error && <LoadError message={queue.error} onRetry={loadAll} />}
      {queue.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading complaints…" />
      ) : items.length === 0 ? !queue.error && (
        <EmptyState>No complaints match the current filters.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Complaints and code enforcement cases (scrollable)" tabIndex={0} style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Complaints and code enforcement cases" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
              <th scope="col" style={{ padding: '8px 6px' }}>#</th>
              {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Received</th>}
              <th scope="col" style={{ padding: '8px 6px' }}>Property</th>
              {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Ordinance</th>}
              <th scope="col" style={{ padding: '8px 6px' }}>Status</th>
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
                <td style={{ padding: '8px 6px', whiteSpace: 'nowrap', fontWeight: 500 }}>
                  <button type="button" className="link-btn" data-focus-key={`complaint-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); openCase(c); }}>
                    {c.complaint_number}
                  </button>
                </td>
                {!selected && <td style={{ padding: '8px 6px', whiteSpace: 'nowrap' }}>{formatLocalDate(c.created_at)}</td>}
                <td style={{ padding: '8px 6px' }}>{c.subject_property_address || '—'}</td>
                {!selected && <td style={{ padding: '8px 6px' }}>{c.ordinance_section || '—'}</td>}
                <td style={{ padding: '8px 6px' }}><ComplaintStatusBadge status={c.status} /></td>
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
        />
        <LoadMore list={queue} noun="complaints" />
        </>
      )}
    </div>
  );
}
