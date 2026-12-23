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

import DataTable from '../../../../core/DataTable.jsx';
import LoadingSkeleton from '../../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import Pagination from '../../../../core/Pagination.jsx';
import LoadError from '../../../../core/LoadError.jsx';
import { LoadMore } from '../../../../core/LoadMore.jsx';
import PostRow from './PostRow.jsx';

export default function PostsCard({ vm }) {
  const { items, list, catFilter, setCatFilter, categories, q, setQ, loadItems, pg, startEdit, openResponses } = vm;
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h2 style={{ margin: 0 }}>All Posts ({items.length}{list.hasMore ? '+' : ''})</h2>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
          <select aria-label="Filter notices by category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} style={{ width: 'auto' }}>
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
          <input aria-label="Search posts"
            placeholder="Search posts…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            style={{ minWidth: 200 }}
          />
        </div>
      </div>

      {list.error && <LoadError message={list.error} onRetry={loadItems} />}
      {list.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading posts…" />
      ) : items.length === 0 ? !list.error && (
        <EmptyState>No posts yet. Create your first news item, public notice, bid/RFP, or job posting above.</EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="All Posts" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="All Posts">
          <thead>
            <tr>
              <th scope="col">Title</th>
              <th scope="col">Category</th>
              <th scope="col">Deadline / Expires</th>
              <th scope="col">Status</th>
              <th scope="col" style={{ width: 200 }}>Actions</th>
            </tr>
          </thead>
          <tbody>
                  {pg.pageItems.map((n) => (
                    <PostRow key={n.id} n={n} startEdit={startEdit} openResponses={openResponses} loadItems={loadItems} />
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
        <LoadMore list={list} noun="posts" />
        </>
      )}
    </div>
  );
}
