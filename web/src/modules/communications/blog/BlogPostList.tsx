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

import WordOptions from '../../../core/WordOptions.jsx';
import LoadError from '../../../core/LoadError.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import Pagination from '../../../core/Pagination.jsx';
import BlogPostRow from './BlogPostRow.jsx';
import type { BlogCategory, BlogPost } from './types.js';
import type { BlogPosts } from './useBlogData.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

/** All posts with their filters and paging. */
export default function BlogPostList({ categories, list, startEditPost, closeDeletedPost }: {
  categories: BlogCategory[];
  list: BlogPosts;
  startEditPost: (post: BlogPost) => void;
  closeDeletedPost: (id: number) => void;
}) {
  const { posts, pages, filter, change } = list;
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">All Blog Posts ({posts.length})</h2>
        <div className="cluster">
          <select aria-label="Filter posts by category" value={filter.category} onChange={(e) => change({ category: e.target.value })} className="keep-size">
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <select aria-label="Status Filter" value={filter.status} onChange={(e) => change({ status: e.target.value })} className="keep-size">
            <option value="">All Statuses</option>
            <WordOptions kind="post_state" />
          </select>
          <input maxLength={SEARCH_LENGTH} aria-label="Search posts or tags"
            placeholder="Search posts or tags…"
            value={filter.q}
            onChange={(e) => change({ q: e.target.value })}
            className="min-lg"
          />
        </div>
      </div>

      {list.error ? (
        <LoadError what="Blog posts" message={list.error} onRetry={list.reload} />
      ) : posts.length === 0 ? (
        <EmptyState>No matching blog posts yet.</EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="All Blog Posts" className="scroll-x">
        <DataTable aria-label="All Blog Posts">
          <thead>
            <tr>
              <th scope="col">Post</th>
              <th scope="col">Category</th>
              <th scope="col">Display Window</th>
              <th scope="col">Comments</th>
              <th scope="col">Status</th>
              <th scope="col" className="col-actions">Actions</th>
            </tr>
          </thead>
          <tbody>
                {pages.pageItems.map((p: BlogPost) => (
                  <BlogPostRow key={p.id} p={p} startEditPost={startEditPost} closeDeletedPost={closeDeletedPost} />
                ))}
                    </tbody>
                  </DataTable>
                  </div>
                  <Pagination
                    page={pages.page}
                    totalPages={pages.totalPages}
                    totalItems={pages.totalItems}
                    pageSize={pages.pageSize}
                    onPageChange={pages.setPage}
                    onPageSizeChange={pages.setPageSize}
                  />
                  </>
                )}
              </div>
  );
}
