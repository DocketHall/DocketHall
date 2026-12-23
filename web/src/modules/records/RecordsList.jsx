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

import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import LoadError from '../../core/LoadError.jsx';
import Pagination from '../../core/Pagination.jsx';
import { LoadMore } from './shared/ListStatus.jsx';
import RecordRow from './RecordRow.jsx';

/** The repository table with its loading, error and paging states. */
export default function RecordsList({ list, pg, selected, openDetail }) {
  const { items, reload: loadRecords } = list;
  return (
    <div className="card" role="region" aria-label="Public records repository" tabIndex={0} style={{ overflowX: 'auto' }}>
      {list.error && <LoadError message={list.error} onRetry={loadRecords} />}
      {list.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading repository records…" />
      ) : items.length === 0 ? !list.error && (
        <EmptyState>No repository records match the current filters.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Public records and contracts (scrollable)" tabIndex={0} style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Public records and contracts" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
              <th scope="col" style={{ padding: '8px 6px' }}>Doc #</th>
              <th scope="col" style={{ padding: '8px 6px' }}>Title</th>
              {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Category</th>}
              {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Counterparty</th>}
              <th scope="col" style={{ padding: '8px 6px' }}>Expires</th>
              <th scope="col" style={{ padding: '8px 6px' }}>Status</th>
              {!selected && <th scope="col" style={{ padding: '8px 6px' }}>Files</th>}
            </tr>
          </thead>
          <tbody>
                {pg.pageItems.map((rec) => (
                  <RecordRow key={rec.id} rec={rec} selected={selected} openDetail={openDetail} />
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
                  <LoadMore list={list} noun="records" />
                  </>
                )}
              </div>
  );
}
