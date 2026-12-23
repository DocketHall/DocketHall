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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, formatDate, formatDateOnly } from '../../core/api.js';
import { checkPdfFileBeforeUpload, getLinkTextWarnings, scrollBehavior, handleTabListKeyDown } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { downloadCsv } from '../../core/csv.js';
import { editedFields } from '../../core/recordForm.js';
import LoadError from '../../core/LoadError.jsx';
import { LoadMore } from '../records/shared/ListStatus.jsx';
import { useDetailFromUrl } from '../records/shared/useDetailFromUrl.js';
import { usePagedList } from '../records/shared/usePagedList.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { usePdfUpload } from '../records/shared/usePdfUpload.js';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import RowActions from '../../core/RowActions.jsx';

const PAGE_SIZE = 200;

const NOTICE_TABS = ['list', 'create', 'notifications'];

const NOTICE_CATEGORIES = [
  { value: 'news', label: 'City News' },
  { value: 'public_notice', label: 'Public Notice' },
  { value: 'bid', label: 'Bid / RFP' },
  { value: 'job', label: 'Job Opening' },
];

const CATEGORY_LABELS = Object.fromEntries(NOTICE_CATEGORIES.map((c) => [c.value, c.label]));

const EMPTY_FORM = {
  title: '',
  category: 'news',
  summary: '',
  body: '',
  department: '',
  contact_info: '',
  attachment_url: '',
  attachment_alt: '',
  deadline_at: '',
  expires_at: '',
  is_pinned: false,
  is_published: true,
};

const noticeToForm = (n) => ({
  title: n.title || '',
  category: n.category || 'news',
  summary: n.summary || '',
  body: n.body || '',
  department: n.department || '',
  contact_info: n.contact_info || '',
  attachment_url: n.attachment_url || '',
  attachment_alt: n.attachment_alt || '',
  deadline_at: n.deadline_at || '',
  expires_at: n.expires_at || '',
  is_pinned: Boolean(n.is_pinned),
  is_published: Boolean(n.is_published),
});

const IMAGE_FILE_RE = /\.(png|jpe?g|webp|gif)$/i;

/** Let the server's "add an image description" refusal mark the description field. */
function markDescriptionError(err) {
  if (!/image description/i.test(err?.message || '')) return err;
  return Object.assign(new Error(err.message), { detail: [{ loc: ['body', 'attachment_alt'], msg: err.message }] });
}

const NOTICE_NOTIFICATION_EVENTS = [
  {
    key: 'notices_responses',
    label: 'New Job Application or Bid Plan-Holder Response',
    description: 'Triggered when a resident or vendor submits an application or bid plan-holder registration.',
  },
  {
    key: 'notices_published',
    label: 'New Public Notice / News / Bid Published',
    description: 'Sent to configured staff recipients whenever a published notice, news post, bid, or job is created.',
  },
];

export default function NoticesManagePage({ me = null, initialTab = '', initialNoticeId = null }) {
  const [catFilter, setCatFilter] = useState('');
  const bidsOn = useFeature('communications', 'bids');
  const jobsOn = useFeature('communications', 'jobs');
  const categories = NOTICE_CATEGORIES.filter((c) => (c.value !== 'bid' || bidsOn) && (c.value !== 'job' || jobsOn));
  const [q, setQ] = useState('');
  const [form, setForm] = useState({ ...EMPTY_FORM });
  // Values the open post was loaded with, so a save sends only edits.
  const [baseForm, setBaseForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState(null);
  // Name of the file already uploaded to the open post.
  const [storedFile, setStoredFile] = useState('');
  const [tab, setTab] = useUrlTab('notices-manage', NOTICE_TABS, 'list', initialTab);
  const [attachFile, setAttachFile] = useState(null);
  const [fileInputKey, setFileInputKey] = useState(0);
  const attachFileRef = useRef(null);
  const [pdfWarn, setPdfWarn] = useState('');
  const [saving, setSaving] = useState(false);
  const [respPanel, setRespPanel] = useState(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const [saveErr, setSaveErr] = useState(null);
  const editHeadingRef = useViewFocus(tab === 'create' ? editingId || 'new' : null);
  const responsesHeadingRef = useViewFocus(respPanel?.notice.id);
  usePageTitle(tab === 'create' ? (editingId ? `Edit: ${baseForm.title}` : 'Create Post')
    : tab === 'notifications' ? 'Email Notifications'
      : respPanel ? `Responses: ${respPanel.notice.title}` : '');

  const loadPage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (catFilter) params.set('category', catFilter);
    if (q.trim()) params.set('q', q.trim());
    if (offset) params.set('offset', String(offset));
    const qs = params.toString() ? `?${params.toString()}` : '';
    const rows = await api(`/api/notices${qs}`);
    return Array.isArray(rows) ? rows : [];
  }, [catFilter, q]);
  const list = usePagedList(loadPage, { pageSize: PAGE_SIZE, delay: q ? 150 : 0 });
  const { items, reload: loadItems } = list;
  const pg = usePagination(items, 25);

  useEffect(() => {
    const onAiAction = () => loadItems();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadItems]);

  // A chosen file belongs to one post: it must never follow staff to another one.
  function clearAttachment() {
    attachFileRef.current = null;
    setAttachFile(null);
    setPdfWarn('');
    setFileInputKey((k) => k + 1);
  }

  async function handleFileChosen(e) {
    const f = e.target.files?.[0] || null;
    attachFileRef.current = f;
    setAttachFile(f);
    setPdfWarn('');
    // The saved description is of the old picture.
    if (f && baseForm.attachment_alt) {
      setForm((prev) => (prev.attachment_alt === baseForm.attachment_alt ? { ...prev, attachment_alt: '' } : prev));
    }
    const res = await checkPdfFileBeforeUpload(f);
    if (attachFileRef.current !== f || !res || res.compliant) return;
    const textCheck = (res.checks || []).find((c) => c.id === 'text');
    if (textCheck && textCheck.status === 'fail') {
      setPdfWarn('WCAG 2.1 AA Warning: This PDF has no selectable text layer (scanned image). Run OCR before publishing.');
    } else {
      setPdfWarn(`WCAG 2.1 AA Warning: Uploaded PDF scored ${res.score}% (${res.summary}). Check Title, Language, and Tagged PDF settings.`);
    }
  }

  function stopEditing() {
    setEditingId(null);
    setBaseForm(EMPTY_FORM);
    setForm({ ...EMPTY_FORM });
    setStoredFile('');
    setSaveErr(null);
    clearAttachment();
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving || !form.title.trim()) return;
    setSaving(true);
    setSaveErr(null);
    // The form is left on success, taking the pressed button with it.
    const restore = editingId ? null : holdFocus();
    const payload = Object.fromEntries(
      Object.entries(form).map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v]),
    );
    let id = editingId;
    let base = baseForm;
    try {
      if (!id) {
        // With a file to attach, the post stays a draft until the file is accepted.
        const created = await api('/api/notices', {
          method: 'POST',
          body: JSON.stringify(attachFile ? { ...payload, is_published: false } : payload),
        });
        if (attachFile) {
          id = created.id;
          base = noticeToForm(created);
          setEditingId(id);
          setBaseForm(base);
          pushAppUrl(`/app/notices-manage/${id}`);
        }
      }
      if (attachFile) {
        const uploaded = await uploadFile(`/api/notices/${id}/attachment`, attachFile, { alt_text: payload.attachment_alt });
        const { attachment_url: url } = uploaded;
        payload.attachment_url = url;
        setStoredFile(uploaded.attachment_filename || attachFile.name);
        base = { ...base, attachment_url: url, attachment_alt: payload.attachment_alt };
        setBaseForm(base);
        setForm((f) => ({ ...f, attachment_url: url }));
        clearAttachment();
      }
      if (id) {
        const changes = editedFields(base, payload);
        if (Object.keys(changes).length) {
          await api(`/api/notices/${id}`, { method: 'PATCH', body: JSON.stringify(changes) });
        }
      }
      showToast(editingId ? 'Post updated' : 'Post created', 'ok');
      stopEditing();
      setTab('list');
      restore?.();
    } catch (err) {
      const shown = markDescriptionError(err);
      setSaveErr(id && !editingId
        ? Object.assign(new Error(`Saved as a draft, not published. ${shown.message}`), { detail: shown.detail })
        : shown);
    } finally {
      setSaving(false);
    }
    await loadItems();
  };

  function startEdit(n, pushUrl = true) {
    if (editingId !== n.id) {
      clearAttachment();
      setEditingId(n.id);
      setBaseForm(noticeToForm(n));
      setForm(noticeToForm(n));
      setStoredFile(n.attachment_filename || '');
    }
    setTab('create', { skipUrl: true });
    const target = `/app/notices-manage/${n.id}`;
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  }

  useDetailFromUrl({
    initialId: initialNoticeId,
    selectedId: editingId,
    items,
    ready: list.loaded || Boolean(list.error),
    onOpen: (n) => startEdit(n, false),
    onClose: () => { if (editingId) stopEditing(); },
    fetchOne: (id) => api(`/api/notices/${id}`),
    onError: (err) => showToast(err.message || 'That post could not be opened', 'error'),
  });

  async function openResponses(n) {
    try {
      const rows = await fetchAllPages(`/api/notices/${n.id}/responses`, { rowsOf: (answer) => answer.items || [], maxPages: Infinity });
      setRespPanel({ notice: n, items: rows });
    } catch (err) {
      showToast(err.message || 'Failed to load responses', 'error');
    }
  }

  const hasPicture = attachFile
    ? IMAGE_FILE_RE.test(attachFile.name)
    : IMAGE_FILE_RE.test(storedFile) && form.attachment_url === baseForm.attachment_url;
  // The server refuses to publish, or to add a picture to a live post, without a description.
  const needsDescription = hasPicture && form.is_published && (Boolean(attachFile) || !editingId || !baseForm.is_published);

  return (
    <section id="section-notices-manage">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>News, Notices, Bids &amp; Jobs</h1>
        <div className="actions">
          {tab !== 'create' && (
            <button type="button" className="btn primary" onClick={() => { if (editingId) stopEditing(); setTab('create'); }}>
              + Create Post
            </button>
          )}
          <a href="/notices" target="_blank" rel="noreferrer" className="btn sm">View Public Notices<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Public notices sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab !== 'notifications'} tabIndex={tab !== 'notifications' ? 0 : -1} type="button" className={`btn sm${tab !== 'notifications' ? ' active' : ''}`} onClick={() => setTab('list')}>
          All Posts ({items.length}{list.hasMore ? '+' : ''})
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {tab === 'create' && (
      <div className="card">
        <h2 ref={editHeadingRef} tabIndex={-1}>{editingId ? 'Edit Post' : 'Create News, Notice, Bid, or Job Posting'}</h2>
        <form onSubmit={handleSubmit}>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="notice-title">Title (required)</label>
              <input
                id="notice-title"
                required
                placeholder="e.g. Public Hearing: Zoning Ordinance Amendment / Street Sweeping RFP"
                value={form.title}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, title: value })); }}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="notice-cat">Category</label>
              <select
                id="notice-cat"
                value={form.category}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, category: value })); }}
              >
                {categories.map((c) => (
                  <option key={c.value} value={c.value}>{c.label}</option>
                ))}
              </select>
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="notice-dept">Department (optional)</label>
              <input
                id="notice-dept"
                placeholder="e.g. Public Works, City Clerk"
                value={form.department}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, department: value })); }}
              />
            </div>
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="notice-summary">Short Summary (shown on list cards)</label>
            <input
              id="notice-summary"
              placeholder="1–2 sentence overview for residents or vendors..."
              value={form.summary}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, summary: value })); }}
            />
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="notice-body">Full Details</label>
            <textarea
              id="notice-body"
              rows={4}
              placeholder="Full announcement, hearing time/location, bid specifications, or job qualifications..."
              value={form.body}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, body: value })); }}
            />
            {getLinkTextWarnings(form.body).map((w) => (
              <div key={w} className="muted" role="status" style={{ color: 'var(--cd-amber-800)', fontSize: '.82rem', marginTop: '.25rem' }}>{w}</div>
            ))}
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="notice-contact">Contact / How to Apply or Submit</label>
              <input
                id="notice-contact"
                placeholder="e.g. clerk@city.gov or City Hall dropbox"
                value={form.contact_info}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, contact_info: value })); }}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 200 }}>
              <label htmlFor="notice-url">Attachment / PDF (URL or Upload)</label>
              <input
                id="notice-url"
                placeholder="https://... or upload below"
                value={form.attachment_url}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, attachment_url: value })); }}
              />
              <input
                key={fileInputKey}
                type="file"
                aria-label="Upload notice attachment"
                accept=".pdf,.png,.jpg,.jpeg,.doc,.docx"
                style={{ marginTop: 4, fontSize: '.8rem' }}
                onChange={handleFileChosen}
              />
              {pdfWarn && (
                <div className="muted" role="alert" style={{ color: 'var(--cd-amber-800)', fontSize: '.8rem', marginTop: 4 }}>
                  {pdfWarn}
                </div>
              )}
            </div>
            {(hasPicture || form.attachment_alt) && (
              <div className="field" style={{ flexBasis: '100%' }}>
                <label htmlFor="notice-alt">Image description{needsDescription ? ' (required)' : ''}</label>
                <input
                  id="notice-alt"
                  required={needsDescription}
                  maxLength={2000}
                  placeholder="What the attached picture shows, for people who cannot see it"
                  value={form.attachment_alt}
                  onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, attachment_alt: value })); }}
                />
              </div>
            )}
            <div className="field" style={{ minWidth: 150 }}>
              <label htmlFor="notice-deadline">Deadline Date (Bids/Jobs)</label>
              <input
                id="notice-deadline"
                type="date"
                value={form.deadline_at}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, deadline_at: value })); }}
              />
            </div>
            <div className="field" style={{ minWidth: 150 }}>
              <label htmlFor="notice-expires">Auto-Hide After Date</label>
              <input
                id="notice-expires"
                type="date"
                value={form.expires_at}
                onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, expires_at: value })); }}
              />
            </div>
          </div>

          <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto', flexShrink: 0 }}
                checked={form.is_published}
                onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_published: checked })); }}
              />
              <span>Published on Public Portal</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto', flexShrink: 0 }}
                checked={form.is_pinned}
                onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_pinned: checked })); }}
              />
              <span>Pin to top</span>
            </label>
          </div>

          <FormError error={saveErr} fields={{ title: 'notice-title', category: 'notice-cat', department: 'notice-dept', summary: 'notice-summary', body: 'notice-body', contact_info: 'notice-contact', attachment_url: 'notice-url', attachment_alt: 'notice-alt', alt_text: 'notice-alt', deadline_at: 'notice-deadline', expires_at: 'notice-expires' }} />
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={saving}>
              {saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Publish Post')}
            </BusyButton>
            <button
              type="button"
              className="btn"
              onClick={() => { stopEditing(); setTab('list'); }}
            >
              Cancel
            </button>
          </div>
        </form>
      </div>
      )}

      {tab === 'list' && (
      <>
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
                <tr key={n.id}>
                  <td>
                    <strong>{n.title}</strong>
                    {n.is_pinned && <span className="badge" style={{ marginLeft: '.4rem', background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>Pinned</span>}
                    {n.summary && <div className="muted" style={{ fontSize: '.82rem' }}>{n.summary}</div>}
                  </td>
                  <td><span className="badge neutral">{CATEGORY_LABELS[n.category] || n.category}</span></td>
                  <td className="muted" style={{ fontSize: '.82rem' }}>
                    {n.deadline_at ? `Due: ${formatDateOnly(n.deadline_at)}` : '—'}
                    {n.expires_at ? ` · Hides: ${formatDateOnly(n.expires_at)}` : ''}
                    <div>Posted {formatDate(n.publish_at)}</div>
                  </td>
                  <td>
                    <span className={`badge ${n.is_published ? 'active' : 'disabled'}`}>
                      {n.is_published ? 'Published' : 'Draft'}
                    </span>
                  </td>
                  <td>
                    <RowActions label={`More actions for notice ${n.title}`} focusGroup="notice-delete">
                      <button type="button" className="btn sm" aria-label={`Edit notice ${n.title}`} data-focus-key={`notice-edit-${n.id}`} onClick={() => startEdit(n)}>Edit</button>
                      {(n.category === 'job' || n.category === 'bid') && (
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Responses for ${n.title}`}
                          data-focus-key={`notice-responses-${n.id}`}
                          onClick={() => openResponses(n)}
                        >
                          Responses
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn sm"
                        aria-label={`${n.is_published ? 'Unpublish' : 'Publish'} notice ${n.title}`}
                        data-focus-key={`notice-publish-${n.id}`}
                        onClick={async (e) => {
                          const restore = holdFocus(e.currentTarget);
                          await api(`/api/notices/${n.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ is_published: !n.is_published }),
                          });
                          await loadItems();
                          announce(`${n.title} ${n.is_published ? 'unpublished' : 'published'}`);
                          restore();
                        }}
                      >
                        {n.is_published ? 'Unpublish' : 'Publish'}
                      </button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete notice ${n.title}`}
                        data-focus-group="notice-delete"
                        onClick={async (e) => {
                          const restore = holdFocus(e.currentTarget);
                          if (!(await confirmAction(`Delete "${n.title}"?`))) return;
                          await api(`/api/notices/${n.id}`, { method: 'DELETE' });
                          await loadItems();
                          announce(`Deleted ${n.title}`);
                          restore();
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

      {respPanel && (
        <div className="card">
          <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 ref={responsesHeadingRef} tabIndex={-1} style={{ margin: 0 }}>
              {respPanel.notice.category === 'job' ? 'Job Applications' : 'Registered Bid Plan-Holders'} — {respPanel.notice.title} ({respPanel.items.length})
            </h2>
            <div className="actions">
              {respPanel.items.length > 0 && (
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => downloadCsv(`notice-${respPanel.notice.id}-responses.csv`, [
                    ['Name', 'Email', 'Phone', 'Organization', 'Note', 'Submitted'],
                    ...respPanel.items.map((r) => [r.applicant_name, r.applicant_email, r.applicant_phone, r.organization, r.cover_note, r.created_at]),
                  ])}
                >
                  Export CSV
                </button>
              )}
              <button type="button" className="btn sm" aria-label="Close responses" onClick={() => setRespPanel(null)}>Close</button>
            </div>
          </div>
          {!respPanel.items.length ? (
            <EmptyState>No responses submitted yet.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label={respPanel.notice.category === 'job' ? 'Job Applications' : 'Registered Bid Plan-Holders'} style={{ overflowX: 'auto' }}>
            <DataTable aria-label={respPanel.notice.category === 'job' ? 'Job Applications' : 'Registered Bid Plan-Holders'}>
              <thead>
                <tr><th scope="col">Name</th><th scope="col">Contact</th><th scope="col">Organization</th><th scope="col">Note</th><th scope="col">Submitted</th></tr>
              </thead>
              <tbody>
                {respPanel.items.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.applicant_name}</strong></td>
                    <td>{[r.applicant_email, r.applicant_phone].filter(Boolean).join(' · ') || '—'}</td>
                    <td>{r.organization || '—'}</td>
                    <td>{r.cover_note || '—'}</td>
                    <td className="muted">{formatDate(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
      )}
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="notices"
        title="News & Notices Email Notifications"
        events={NOTICE_NOTIFICATION_EVENTS}
      />
      )}
      {overrideDialog}
    </section>
  );
}
