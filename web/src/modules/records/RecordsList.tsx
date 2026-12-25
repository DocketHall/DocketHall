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
import RecordRow from './RecordRow.jsx';
import type { useRecordLists } from './useRecordLists.js';
import type { RepositoryRecord } from './types.js';

/** The repository table with its loading, error and paging states. */
export default function RecordsList({ list, pg, selected, openDetail }: {
  list: ReturnType<typeof useRecordLists>['list'];
  pg: ReturnType<typeof useRecordLists>['pg'];
  selected: RepositoryRecord | null;
  openDetail: (rec: RepositoryRecord) => void;
}) {
  const loadRecords = list.reload;
  const items: RepositoryRecord[] = list.items;
  return (
    <div className="card scroll-x" role="region" aria-label="Public records repository" tabIndex={0}>
      {list.error && <LoadError message={list.error} onRetry={loadRecords} />}
      {list.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading repository records…" />
      ) : items.length === 0 ? !list.error && (
        <EmptyState>No repository records match the current filters.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Public records and contracts (scrollable)" tabIndex={0} className="scroll-x">
        <DataTable aria-label="Public records and contracts">
          <thead>
            <tr>
              <th scope="col">Doc #</th>
              <th scope="col">Title</th>
              {!selected && <th scope="col">Category</th>}
              {!selected && <th scope="col">Counterparty</th>}
              <th scope="col">Expires</th>
              <th scope="col">Status</th>
              {!selected && <th scope="col">Files</th>}
            </tr>
          </thead>
          <tbody>
                {pg.pageItems.map((rec: RepositoryRecord) => (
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
                    more={list}
                  />
                  </>
                )}
              </div>
  );
}
