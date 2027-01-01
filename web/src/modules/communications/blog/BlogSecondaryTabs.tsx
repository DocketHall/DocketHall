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


import FilterChips from '../../../core/FilterChips.jsx';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import React, { useState } from 'react';
import OpenProblem from '../../../core/OpenProblem.jsx';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { useApi } from '../../../core/useApi.js';
import type { BlogCategory, CommentQueue, QueuedComment } from './types.js';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { api, formatDate } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import Pagination, { usePagination } from '../../../core/Pagination.jsx';
import ModuleNotificationsCard from '../../../core/ModuleNotificationsCard.jsx';
import RowActions from '../../../core/RowActions.jsx';
import BlogCategoryList from './BlogCategoryList.jsx';
import type { BrandingOut, SavedBrandingOut } from '../../../core/apiTypes/index.js';
import BlogCategoryForm from './BlogCategoryForm.jsx';
import HomeFeedForm from './HomeFeedForm.jsx';
import { BLOG_NOTIFICATION_EVENTS } from './blogFields.js';
import { useFormRecord } from '../useFormRecord.js';

export function BlogCategoriesTab({ categories }: { categories: BlogCategory[] }) {
  // Drawn only once the categories are here.
  const { record, visit, address, open, close, keep } = useFormRecord('blog-manage/categories', { items: categories, ready: true });
  const headingRef = useViewFocus(record?.id);
  return (
        <>
          <OpenProblem opened={address} what="category" />
          <CreatePanel label="+ Add Category" editing={Boolean(record)} savedCount={categories.length}>
            <div className="card">
              <h2 ref={headingRef} tabIndex={-1}>{record ? 'Edit Blog Category' : 'Add Blog Category'}</h2>
              <BlogCategoryForm category={record} visit={visit} onKeep={keep} onClose={close} />
            </div>
          </CreatePanel>

          <BlogCategoryList
            categories={categories}
            startEditCategory={(c) => open(c.id)}
            closeDeletedCategory={(id) => { if (id === record?.id) close(); }}
          />
        </>
  );
}

const COMMENTS_PER_PAGE = 50;

interface BlogCommentsTabProps {
  commentsError?: string;
  commentData: CommentQueue;
  commentFilter: string;
  setCommentFilter: (filter: string) => void;
  onRetry: () => unknown;
}

export function BlogCommentsTab({ commentsError = '', commentData, commentFilter, setCommentFilter, onRetry }: BlogCommentsTabProps) {
  const pg = usePagination(commentData.items, COMMENTS_PER_PAGE);
  return (
        <div className="card">
          <div className="between wraps-head">
            <h2 className="flush">Resident Comment Moderation</h2>
            <FilterChips
              label="Filter comments by status"
              choices={[
                { id: 'pending', label: 'Pending', count: commentData.counts.pending || 0 },
                { id: 'approved', label: 'Approved', count: commentData.counts.approved || 0 },
                { id: 'rejected', label: 'Rejected', count: commentData.counts.rejected || 0 },
                { id: 'all', label: 'All' },
              ]}
              value={commentFilter}
              onChange={setCommentFilter}
            />
          </div>

          {commentsError ? (
            <LoadError what="Comments" message={commentsError} onRetry={onRetry} />
          ) : commentData.items.length === 0 ? (
            <EmptyState>No comments in this queue.</EmptyState>
          ) : (
            <>
            <div role="region" tabIndex={0} aria-label="Resident Comment Moderation" className="scroll-x">
            <DataTable aria-label="Resident Comment Moderation">
              <thead>
                <tr>
                  <th scope="col">Author</th>
                  <th scope="col">Post</th>
                  <th scope="col">Comment</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="col-actions">Actions</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((cm: QueuedComment) => {
                  return (
                    <tr key={cm.id}>
                      <td>
                        <strong>{cm.author_name}</strong>
                        {cm.author_email && <div className="muted small-text">{cm.author_email}</div>}
                        <div className="muted small-text">{formatDate(cm.created_at)}</div>
                      </td>
                      <td>
                        <div className="strong">{cm.post_title}</div>
                        <div className="muted small-text">{cm.category_name}</div>
                      </td>
                      <td className="excerpt keep-lines">{cm.body}</td>
                      <td>
                        <StatusBadge kind="blog_comment_status" status={cm.status} />
                      </td>
                      <td>
                        <RowActions label={`More actions for comment by ${cm.author_name || cm.id}`}>
                          {cm.status !== 'approved' && (
                            <button
                              type="button"
                              className="btn sm primary"
                              aria-label={`Approve comment by ${cm.author_name || cm.id}`}
                              onClick={async () => {
                                await api(`/api/blog/comments/${cm.id}`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ status: 'approved' }),
                                });
                                await refresh('/api/blog');
                              }}
                            >
                              Approve
                            </button>
                          )}
                          {cm.status !== 'rejected' && (
                            <button
                              type="button"
                              className="btn sm"
                              aria-label={`Reject comment by ${cm.author_name || cm.id}`}
                              onClick={async () => {
                                await api(`/api/blog/comments/${cm.id}`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ status: 'rejected' }),
                                });
                                await refresh('/api/blog');
                              }}
                            >
                              Reject
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete comment by ${cm.author_name || cm.id}`}
                            onClick={async () => {
                              await api(`/api/blog/comments/${cm.id}`, { method: 'DELETE' });
                              await refresh('/api/blog');
                            }}
                          >
                            Delete
                          </button>
                        </RowActions>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={pg.page} totalPages={pg.totalPages} totalItems={pg.totalItems} pageSize={pg.pageSize}
              onPageChange={pg.setPage} onPageSizeChange={pg.setPageSize}
            />
            </>
          )}
        </div>
  );
}

export function BlogSettingsTab() {
  const branding = useApi<BrandingOut>('/api/branding', { once: true });
  const [saved, setSaved] = useState<SavedBrandingOut>();
  const settings = saved ?? branding.data;
  return (
        <>
          <div className="card">
            <h2 className="flush-top">Main Page Blog Feed Display</h2>
            <p className="muted flush-top small-text">
              Control whether recent blog entries appear on the public main page, how many entries to show, and how they are presented.
              Only categories with <strong>Show Posts on Portal Homepage Feed</strong> enabled appear on the main page.
            </p>
            {/* Saving without the settings read would replace them with the usual ones. */}
            {branding.error ? <LoadError what="These settings" onRetry={branding.reload} /> : !settings ? <LoadingSkeleton label="Loading these settings…" /> : (
              <HomeFeedForm settings={settings} onSaved={setSaved} />
            )}
          </div>

          <ModuleNotificationsCard
            moduleId="blog"
            title="Blog Email Notifications"
            events={BLOG_NOTIFICATION_EVENTS}
          />
        </>
  );
}
