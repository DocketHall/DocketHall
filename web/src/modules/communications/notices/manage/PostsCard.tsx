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
import PostRow from './PostRow.jsx';
import { useNoticeCategories } from './useNoticeCategories.js';
import type { NoticesList } from './useNoticesList.js';
import type { Notice } from '../../types.js';
import { SEARCH_LENGTH } from '../../../../core/searchWords.js';

interface PostsCardProps {
  posts: NoticesList;
  startEdit: (notice: Notice) => void;
  openResponses: (notice: Notice) => void;
}

export default function PostsCard({ posts, startEdit, openResponses }: PostsCardProps) {
  const { items, list, pg, filter, change } = posts;
  const categories = useNoticeCategories();
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">All Posts ({items.length}{list.hasMore ? '+' : ''})</h2>
        <div className="cluster">
          <select aria-label="Filter notices by category" value={filter.category} onChange={(e) => change({ category: e.target.value })} className="keep-size">
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
          <input maxLength={SEARCH_LENGTH} aria-label="Search posts"
            placeholder="Search posts…"
            value={filter.q}
            onChange={(e) => change({ q: e.target.value })}
            className="min-lg"
          />
        </div>
      </div>

      {list.error && <LoadError message={list.error} onRetry={list.reload} />}
      {list.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading posts…" />
      ) : items.length === 0 ? !list.error && (
        <EmptyState>
          {filter.q.trim() || filter.category ? 'No posts match your search or category.' : 'No posts yet. Create your first news item, public notice, bid/RFP, or job posting above.'}
        </EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="All Posts" className="scroll-x">
        <DataTable aria-label="All Posts">
          <thead>
            <tr>
              <th scope="col">Title</th>
              <th scope="col">Category</th>
              <th scope="col">Deadline / Expires</th>
              <th scope="col">Status</th>
              <th scope="col" className="col-actions">Actions</th>
            </tr>
          </thead>
          <tbody>
                  {pg.pageItems.map((n: Notice) => (
                    <PostRow key={n.id} n={n} startEdit={startEdit} openResponses={openResponses} />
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
