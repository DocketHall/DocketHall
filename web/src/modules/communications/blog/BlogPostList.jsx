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
import Pagination from '../../../core/Pagination.jsx';
import BlogPostRow from './BlogPostRow.jsx';

/** All posts with their filters and paging. */
export default function BlogPostList({ data, startEditPost }) {
  const {
    categories, posts, postsPg, postsError, catFilter, setCatFilter, statusFilter, setStatusFilter,
    q, setQ, loadPosts, loadCategories,
  } = data;
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h2 style={{ margin: 0 }}>All Blog Posts ({posts.length})</h2>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
          <select aria-label="Filter posts by category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} style={{ width: 'auto' }}>
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: 'auto' }}>
            <option value="">All Statuses</option>
            <option value="published">Published</option>
            <option value="draft">Draft</option>
            <option value="scheduled">Scheduled</option>
            <option value="expired">Expired</option>
          </select>
          <input aria-label="Search posts or tags"
            placeholder="Search posts or tags…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            style={{ minWidth: 200 }}
          />
        </div>
      </div>

      {postsError ? (
        <div role="alert" className="error-msg">
          Blog posts could not be loaded: {postsError}{' '}
          <button type="button" className="btn sm" onClick={loadPosts}>Try Again</button>
        </div>
      ) : posts.length === 0 ? (
        <EmptyState>No matching blog posts yet.</EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="All Blog Posts" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="All Blog Posts">
          <thead>
            <tr>
              <th scope="col">Post</th>
              <th scope="col">Category</th>
              <th scope="col">Display Window</th>
              <th scope="col">Comments</th>
              <th scope="col">Status</th>
              <th scope="col" style={{ width: 210 }}>Actions</th>
            </tr>
          </thead>
          <tbody>
                {postsPg.pageItems.map((p) => (
                  <BlogPostRow key={p.id} p={p} startEditPost={startEditPost} loadPosts={loadPosts} loadCategories={loadCategories} />
                ))}
                    </tbody>
                  </DataTable>
                  </div>
                  <Pagination
                    page={postsPg.page}
                    totalPages={postsPg.totalPages}
                    totalItems={postsPg.totalItems}
                    pageSize={postsPg.pageSize}
                    onPageChange={postsPg.setPage}
                    onPageSizeChange={postsPg.setPageSize}
                  />
                  </>
                )}
              </div>
  );
}
