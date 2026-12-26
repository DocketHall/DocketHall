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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import { api } from '../../../core/api.js';
import RowActions from '../../../core/RowActions.jsx';
import type { BlogCategory } from './types.js';

interface BlogCategoryListProps {
  categories: BlogCategory[];
  POLICY_LABELS: Record<string, string>;
  startEditCategory: (category: BlogCategory) => void;
  closeDeletedCategory: (id: number) => void;
  loadCategories: () => unknown;
  loadPosts: () => unknown;
  loadComments: () => unknown;
}

export default function BlogCategoryList({
  categories,
  POLICY_LABELS,
  startEditCategory,
  closeDeletedCategory,
  loadCategories,
  loadPosts,
  loadComments,
}: BlogCategoryListProps) {
  return (
    <div className="card">
      <h2>Blog Categories ({categories.length})</h2>
      <div role="region" tabIndex={0} aria-label="Blog Categories" className="scroll-x">
      <DataTable aria-label="Blog Categories">
        <thead>
          <tr>
            <th scope="col">Name &amp; Description</th>
            <th scope="col">Comments</th>
            <th scope="col">RSS Policy</th>
            <th scope="col">Posts</th>
            <th scope="col">Visibility</th>
            <th scope="col" className="col-actions">Actions</th>
          </tr>
        </thead>
        <tbody>
          {categories.map((c) => (
            <tr key={c.id}>
              <td>
                <strong>{c.name}</strong>
                {c.description && <div className="muted small-text">{c.description}</div>}
              </td>
              <td><span className="badge neutral">{POLICY_LABELS[c.comment_policy] || c.comment_policy}</span></td>
              <td><span className="badge neutral">{POLICY_LABELS[c.rss_policy] || c.rss_policy}</span></td>
              <td className="muted">{c.published_count} published / {c.post_count} total</td>
              <td>
                <span className={`badge ${c.is_public ? 'active' : 'disabled'}`}>
                  {c.is_public ? 'Public' : 'Hidden'}
                </span>
              </td>
              <td>
                <RowActions label={`More actions for category ${c.name}`}>
                  <button type="button" className="btn sm" aria-label={`Edit category ${c.name}`} onClick={() => startEditCategory(c)}>Edit</button>
                  <a
                    href={`/api/blog/rss.xml?category=${encodeURIComponent(c.slug)}`}
                    target="_blank"
                    rel="noreferrer"
                    className="btn sm"
                    aria-label={`RSS feed for ${c.name} (opens in new tab)`}
                  >
                    RSS
                  <span className="sr-only"> (opens in new tab)</span></a>
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Delete category ${c.name}`}
                    onClick={async () => {
                      if (!(await confirmAction(`Delete category "${c.name}" and all of its posts and comments?`))) return;
                      await api(`/api/blog/categories/${c.id}`, { method: 'DELETE' });
                      closeDeletedCategory(c.id);
                      await Promise.all([loadCategories(), loadPosts(), loadComments()]);
                    }}
                  >
                    Delete
                  </button>
                </RowActions>
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
      </div>
    </div>
  );
}
