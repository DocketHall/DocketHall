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
import EmptyState from '../../../core/EmptyState.jsx';
import { api, formatDate } from '../../../core/api.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import Pagination, { usePagination } from '../../../core/Pagination.jsx';
import ModuleNotificationsCard from '../../../core/ModuleNotificationsCard.jsx';
import RichTextEditor from '../../../core/RichTextEditor.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import RowActions from '../../../core/RowActions.jsx';

export function BlogCategoriesTab({
  categories, editCatId, catForm, setCatForm,
  COMMENT_POLICY_OPTIONS, RSS_POLICY_OPTIONS, POLICY_LABELS, saving, handleSaveCategory,
  resetCategoryForm, formError, headingRef, catImageInputKey, setCatImageFile, editingCatObj, setEditingCatObj,
  loadCategories, loadPosts, loadComments, startEditCategory, showToast,
}) {
  return (
        <>
          <CreatePanel label="+ Add Category" editing={Boolean(editCatId)} savedCount={categories.length}>
            <div className="card">
              <h2 ref={headingRef} tabIndex={-1}>{editCatId ? 'Edit Blog Category' : 'Add Blog Category'}</h2>
              <form onSubmit={handleSaveCategory}>
                <FormError error={formError} fields={{ name: 'blog-cat-name', comment_policy: 'blog-cat-comments', rss_policy: 'blog-cat-rss', sort_order: 'blog-cat-order', description: 'blog-cat-desc', header_text: 'blog-cat-header' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 210 }}>
                    <label htmlFor="blog-cat-name">Blog Category Name (required)</label>
                    <input
                      id="blog-cat-name"
                      required
                      placeholder="e.g. Mayor's Corner, Public Works Updates"
                      value={catForm.name}
                      onChange={(e) => { const { value } = e.target; setCatForm((f) => ({ ...f, name: value })); }}
                    />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="blog-cat-comments">Comments Option</label>
                    <select
                      id="blog-cat-comments"
                      value={catForm.comment_policy}
                      onChange={(e) => { const { value } = e.target; setCatForm((f) => ({ ...f, comment_policy: value })); }}
                    >
                      {COMMENT_POLICY_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="blog-cat-rss">RSS Feed Behavior</label>
                    <select
                      id="blog-cat-rss"
                      value={catForm.rss_policy}
                      onChange={(e) => { const { value } = e.target; setCatForm((f) => ({ ...f, rss_policy: value })); }}
                    >
                      {RSS_POLICY_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="blog-cat-order">Order</label>
                    <input
                      id="blog-cat-order"
                      type="number"
                      value={catForm.sort_order}
                      onChange={(e) => { const { value } = e.target; setCatForm((f) => ({ ...f, sort_order: value })); }}
                    />
                  </div>
                </div>

                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="blog-cat-desc">Short Description</label>
                  <input
                    id="blog-cat-desc"
                    placeholder="Brief summary of what this blog category covers..."
                    value={catForm.description}
                    onChange={(e) => { const { value } = e.target; setCatForm((f) => ({ ...f, description: value })); }}
                  />
                </div>

                <div style={{ marginBottom: '.75rem' }}>
                  <RichTextEditor
                    id="blog-cat-header"
                    label="Custom Page / Category Header Text"
                    rows={6}
                    placeholder="Add custom formatted text shown at the top of this blog category page..."
                    value={catForm.header_text}
                    onChange={(next) => setCatForm((f) => ({ ...f, header_text: next }))}
                    helpText="Appears above posts whenever residents filter or browse this category."
                  />
                </div>

                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="blog-cat-img">Category Banner Image (PNG, JPEG, GIF, WEBP)</label>
                  <input
                    key={catImageInputKey}
                    id="blog-cat-img"
                    type="file"
                    accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
                    style={{ width: 'auto' }}
                    onChange={(e) => setCatImageFile(e.target.files?.[0] || null)}
                  />
                  {editingCatObj?.has_image && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginTop: '.35rem' }}>
                      <img
                        src={`${editingCatObj.image_url}?v=${editingCatObj.updated_at || ''}`}
                        alt={editingCatObj.name}
                        style={{ height: 52, width: 96, objectFit: 'cover', borderRadius: 4, border: '1px solid var(--cd-slate-300)' }}
                      />
                      <button
                        type="button"
                        className="btn sm danger"
                        onClick={async () => {
                          if (!(await confirmAction('Remove the banner image from this category?'))) return;
                          const updated = await api(`/api/blog/categories/${editingCatObj.id}/image`, { method: 'DELETE' });
                          setEditingCatObj(updated);
                          await loadCategories();
                          showToast('Category image removed', 'ok');
                        }}
                      >
                        Remove Image
                      </button>
                    </div>
                  )}
                </div>

                <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto', flexShrink: 0 }}
                      checked={catForm.is_public}
                      onChange={(e) => { const { checked } = e.target; setCatForm((f) => ({ ...f, is_public: checked })); }}
                    />
                    <span>Visible on Public Portal</span>
                  </label>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto', flexShrink: 0 }}
                      checked={catForm.allow_subscriptions}
                      onChange={(e) => { const { checked } = e.target; setCatForm((f) => ({ ...f, allow_subscriptions: checked })); }}
                    />
                    <span>Allow Email Subscriptions</span>
                  </label>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto', flexShrink: 0 }}
                      checked={catForm.show_on_home}
                      onChange={(e) => { const { checked } = e.target; setCatForm((f) => ({ ...f, show_on_home: checked })); }}
                    />
                    <span>Show Posts on Portal Homepage Feed</span>
                  </label>
                </div>

                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={saving}>
                    {saving ? 'Saving…' : (editCatId ? 'Save Category' : 'Add Category')}
                  </BusyButton>
                  {editCatId && (
                    <button type="button" className="btn" onClick={resetCategoryForm}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </div>
          </CreatePanel>

          <div className="card">
            <h2>Blog Categories ({categories.length})</h2>
            <div role="region" tabIndex={0} aria-label="Blog Categories" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Blog Categories">
              <thead>
                <tr>
                  <th scope="col">Name &amp; Description</th>
                  <th scope="col">Comments</th>
                  <th scope="col">RSS Policy</th>
                  <th scope="col">Posts</th>
                  <th scope="col">Visibility</th>
                  <th scope="col" style={{ width: 210 }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {categories.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <strong>{c.name}</strong>
                      {c.description && <div className="muted" style={{ fontSize: '.81rem' }}>{c.description}</div>}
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
        </>
  );
}

const COMMENTS_PER_PAGE = 50;

export function BlogCommentsTab({ commentsError = '', commentData, commentFilter, setCommentFilter, STATUS_BADGE, loadComments, loadPosts }) {
  const pg = usePagination(commentData.items, COMMENTS_PER_PAGE);
  return (
        <div className="card">
          <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 style={{ margin: 0 }}>Resident Comment Moderation</h2>
            <div className="actions" role="group" aria-label="Filter comments by status">
              {[
                { key: 'pending', label: `Pending (${commentData.counts.pending || 0})` },
                { key: 'approved', label: `Approved (${commentData.counts.approved || 0})` },
                { key: 'rejected', label: `Rejected (${commentData.counts.rejected || 0})` },
                { key: 'all', label: 'All' },
              ].map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  aria-pressed={commentFilter === opt.key}
                  className={`category-chip${commentFilter === opt.key ? ' active' : ''}`}
                  onClick={() => setCommentFilter(opt.key)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {commentsError ? (
            <div role="alert" className="error-msg">
              Comments could not be loaded: {commentsError}{' '}
              <button type="button" className="btn sm" onClick={loadComments}>Try Again</button>
            </div>
          ) : commentData.items.length === 0 ? (
            <EmptyState>No comments in this queue.</EmptyState>
          ) : (
            <>
            <div role="region" tabIndex={0} aria-label="Resident Comment Moderation" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Resident Comment Moderation">
              <thead>
                <tr>
                  <th scope="col">Author</th>
                  <th scope="col">Post</th>
                  <th scope="col">Comment</th>
                  <th scope="col">Status</th>
                  <th scope="col" style={{ width: 220 }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((cm) => {
                  const st = STATUS_BADGE[cm.status] || STATUS_BADGE.pending;
                  return (
                    <tr key={cm.id}>
                      <td>
                        <strong>{cm.author_name}</strong>
                        {cm.author_email && <div className="muted" style={{ fontSize: '.8rem' }}>{cm.author_email}</div>}
                        <div className="muted" style={{ fontSize: '.78rem' }}>{formatDate(cm.created_at)}</div>
                      </td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{cm.post_title}</div>
                        <div className="muted" style={{ fontSize: '.78rem' }}>{cm.category_name}</div>
                      </td>
                      <td style={{ whiteSpace: 'pre-wrap', maxWidth: 340, fontSize: '.88rem' }}>{cm.body}</td>
                      <td>
                        <span className={`badge ${st.cls || ''}`} style={st.style}>{st.label}</span>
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
                                await Promise.all([loadComments(), loadPosts()]);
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
                                await Promise.all([loadComments(), loadPosts()]);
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
                              if (!(await confirmAction(`Permanently delete the comment by ${cm.author_name || 'this resident'}?`))) return;
                              await api(`/api/blog/comments/${cm.id}`, { method: 'DELETE' });
                              await Promise.all([loadComments(), loadPosts()]);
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

export function BlogSettingsTab({
  homeBlogEnabled, setHomeBlogEnabled, homeBlogCount, setHomeBlogCount,
  homeBlogStyle, setHomeBlogStyle, homeBlogPosition, setHomeBlogPosition,
  homeBlogHeading, setHomeBlogHeading, savingHomeBlog, handleSaveHomeBlogSettings, formError, events,
}) {
  return (
        <>
          <div className="card">
            <h2 style={{ marginTop: 0 }}>Main Page Blog Feed Display</h2>
            <p className="muted" style={{ marginTop: 0, fontSize: '.88rem' }}>
              Control whether recent blog entries appear on the public main page, how many entries to show, and how they are presented.
              Only categories with <strong>Show Posts on Portal Homepage Feed</strong> enabled appear on the main page.
            </p>
            <form onSubmit={handleSaveHomeBlogSettings}>
              <FormError error={formError} />
              <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: homeBlogEnabled ? '.85rem' : '1rem', cursor: 'pointer', fontWeight: 600 }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={homeBlogEnabled}
                  onChange={(e) => setHomeBlogEnabled(e.target.checked)}
                />
                <span>Show recent blog entries on the main page</span>
              </label>
              {homeBlogEnabled && (
                <div className="row" style={{ marginBottom: '1rem' }}>
                  <div className="field" style={{ width: 150 }}>
                    <label htmlFor="blog-adm-home-count">Entries to Show (1–20)</label>
                    <input
                      id="blog-adm-home-count"
                      type="number"
                      min={1}
                      max={20}
                      value={homeBlogCount}
                      onChange={(e) => setHomeBlogCount(e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="blog-adm-home-style">Display Style</label>
                    <select
                      id="blog-adm-home-style"
                      value={homeBlogStyle}
                      onChange={(e) => setHomeBlogStyle(e.target.value)}
                    >
                      <option value="cards">Summary Cards</option>
                      <option value="full">Full Blog Entries</option>
                    </select>
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="blog-adm-home-pos">Placement</label>
                    <select
                      id="blog-adm-home-pos"
                      value={homeBlogPosition}
                      onChange={(e) => setHomeBlogPosition(e.target.value)}
                    >
                      <option value="below_services">Below City Services</option>
                      <option value="above_services">Above City Services</option>
                    </select>
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 200 }}>
                    <label htmlFor="blog-adm-home-heading">Section Heading (optional)</label>
                    <input
                      id="blog-adm-home-heading"
                      placeholder="Latest from the Blog"
                      value={homeBlogHeading}
                      onChange={(e) => setHomeBlogHeading(e.target.value)}
                    />
                  </div>
                </div>
              )}
              <BusyButton type="submit" className="btn primary" busy={savingHomeBlog}>
                {savingHomeBlog ? 'Saving…' : 'Save Display Settings'}
              </BusyButton>
            </form>
          </div>

          <ModuleNotificationsCard
            moduleId="blog"
            title="Blog Email Notifications"
            events={events}
          />
        </>
  );
}
