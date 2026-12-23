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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import { api } from '../../../core/api.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import { changedFields, formPayload } from '../../../core/formFields.js';
import { getLinkTextWarnings, scrollBehavior, handleTabListKeyDown } from '../../../core/a11y.js';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { useEditAddress } from '../../../core/useEditAddress.js';

const PAGES_TABS = ['pages', 'links'];
import RichTextEditor from '../../../core/RichTextEditor.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import FormError from '../../../core/FormError.jsx';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import RowActions from '../../../core/RowActions.jsx';

const EMPTY_PAGE = {
  title: '',
  category: 'City Services',
  summary: '',
  body: '',
  sort_order: /** @type {number | string} */ (0),
  is_public: true,
};

const EMPTY_LINK = {
  label: '',
  description: '',
  url: '',
  sort_order: /** @type {number | string} */ (0),
  is_public: true,
};

export default function PagesManagePage({ initialTab = '' }) {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useUrlTab('pages-manage', PAGES_TABS, 'pages', initialTab);
  const [pages, setPages] = useState([]);
  const [links, setLinks] = useState([]);

  const [pageForm, setPageForm] = useState({ ...EMPTY_PAGE });
  const [editPageId, setEditPageId] = useState(null);
  const pageHeadingRef = useViewFocus(editPageId);
  const [pageError, setPageError] = useState(null);
  useEffect(() => { setPageError(null); }, [editPageId]);

  const [linkForm, setLinkForm] = useState({ ...EMPTY_LINK });
  const [editLinkId, setEditLinkId] = useState(null);
  const linkHeadingRef = useViewFocus(editLinkId);
  const [linkError, setLinkError] = useState(null);
  useEffect(() => { setLinkError(null); }, [editLinkId]);

  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  // The records as they were opened, so that saving sends only what was changed.
  const openedRef = useRef({ page: null, link: null });
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    const [pRows, lRows] = await Promise.all([
      api('/api/pages'),
      api('/api/pages/quick-links'),
    ]);
    setPages(Array.isArray(pRows) ? pRows : []);
    setLinks(Array.isArray(lRows) ? lRows : []);
    setLoadError('');
  }, []);

  const retryLoad = useCallback(() => {
    loadAll().catch((e) => setLoadError(e.message || 'Pages could not be loaded'));
  }, [loadAll]);

  useEffect(() => { retryLoad(); }, [retryLoad]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  const openPage = (row) => { openedRef.current.page = row; setEditPageId(row.id); setPageForm({ ...row }); window.scrollTo?.({ top: 0, behavior: scrollBehavior() }); };
  useEditAddress('page', {
    rows: pages, editingId: editPageId, open: openPage,
    close: () => { setEditPageId(null); setPageForm({ ...EMPTY_PAGE }); },
  });
  const openLink = (row) => { openedRef.current.link = row; setEditLinkId(row.id); setLinkForm({ ...row }); };
  useEditAddress('link', {
    rows: links, editingId: editLinkId, open: openLink,
    close: () => { setEditLinkId(null); setLinkForm({ ...EMPTY_LINK }); },
  });

  const savePage = async (e) => {
    e.preventDefault();
    setPageError(null);
    if (!pageForm.title.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_PAGE, pageForm);
      payload.category = payload.category || 'City Services';
      if (editPageId) {
        await api(`/api/pages/${editPageId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_PAGE, openedRef.current.page))) });
        showToast('Page updated', 'ok');
      } else {
        await api('/api/pages', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Page created', 'ok');
      }
      setEditPageId(null);
      setPageForm({ ...EMPTY_PAGE });
      await loadAll();
    } catch (err) {
      setPageError(err);
    } finally {
      setBusy(false);
    }
  };

  const saveLink = async (e) => {
    e.preventDefault();
    setLinkError(null);
    if (!linkForm.label.trim() || !linkForm.url.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_LINK, linkForm);
      if (editLinkId) {
        await api(`/api/pages/quick-links/${editLinkId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_LINK, openedRef.current.link))) });
        showToast('Quick link updated', 'ok');
      } else {
        await api('/api/pages/quick-links', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Quick link added', 'ok');
      }
      setEditLinkId(null);
      setLinkForm({ ...EMPTY_LINK });
      await loadAll();
    } catch (err) {
      setLinkError(err);
    } finally {
      setBusy(false);
    }
  };

  usePageTitle({ pages: 'Info Pages', links: 'Quick Links' }[tab]);

  return (
    <section ref={keepRef} id="section-pages-manage">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h1 style={{ margin: 0 }}>City Pages &amp; Quick Links</h1>
        <div className="actions">
          <BusyButton
            type="button"
            className="btn sm"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const res = await api('/api/pages/seed-legal-templates', { method: 'POST' });
                showToast(
                  res.created?.length
                    ? `Created ${res.created.length} hidden draft page(s). Review each one, then publish it.`
                    : 'All legal & accessibility pages already exist',
                  'ok',
                );
                await loadAll();
              } catch (err) {
                showToast(err.message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            Seed Legal &amp; Accessibility Templates
          </BusyButton>
          <a href="/pages" target="_blank" rel="noreferrer" className="btn sm">View Public Pages &amp; Links<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      {loadError && (
        <div role="alert" className="error-msg">
          Pages and links could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={retryLoad}>Try Again</button>
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Website pages sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'pages'} tabIndex={tab === 'pages' ? 0 : -1} type="button" className={`btn sm${tab === 'pages' ? ' active' : ''}`} onClick={() => setTab('pages')}>
          City Info Pages ({pages.length})
        </button>
        <button role="tab" aria-selected={tab === 'links'} tabIndex={tab === 'links' ? 0 : -1} type="button" className={`btn sm${tab === 'links' ? ' active' : ''}`} onClick={() => setTab('links')}>
          Quick Links ({links.length})
        </button>
      </div>

      {tab === 'pages' && (
        <>
          <CreatePanel label="+ Add Page" editing={Boolean(editPageId)} savedCount={pages.length}>
            <div className="card">
              <h2 ref={pageHeadingRef} tabIndex={-1}>{editPageId ? 'Edit Info Page' : 'Create City Info Page'}</h2>
              <form onSubmit={savePage}>
                <FormError error={pageError} fields={{ title: 'pg-title', category: 'pg-cat', sort_order: 'pg-sort', summary: 'pg-sum', body: 'pg-body' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 220 }}>
                    <label htmlFor="pg-title">Page Title (required)</label>
                    <input id="pg-title" required placeholder="e.g. Trash & Recycling, Water Billing" value={pageForm.title} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, title: value })); }} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="pg-cat">Category</label>
                    <input id="pg-cat" placeholder="e.g. City Services, Utilities" value={pageForm.category} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, category: value })); }} />
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="pg-sort">Order</label>
                    <input id="pg-sort" type="number" value={pageForm.sort_order} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, sort_order: value })); }} />
                  </div>
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="pg-sum">Short Summary</label>
                  <input id="pg-sum" value={pageForm.summary} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, summary: value })); }} />
                </div>
                <div style={{ marginBottom: '.75rem' }}>
                  <RichTextEditor
                    id="pg-body"
                    label="Page Content (Rich Custom Formatting)"
                    rows={8}
                    value={pageForm.body}
                    onChange={(next) => setPageForm((f) => ({ ...f, body: next }))}
                    helpText="Supports headings, bold/italic, bullet/numbered lists, callout quotes, links, and dividers."
                  />
                </div>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem', marginBottom: '.85rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={pageForm.is_public} onChange={(e) => { const { checked } = e.target; setPageForm((f) => ({ ...f, is_public: checked })); }} />
                  <span>Published on Public Portal</span>
                </label>
                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={busy}>
                    {busy ? 'Saving…' : (editPageId ? 'Save Page' : 'Publish Page')}
                  </BusyButton>
                  {editPageId && (
                    <button type="button" className="btn" onClick={() => { setEditPageId(null); setPageForm({ ...EMPTY_PAGE }); }}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </div>
          </CreatePanel>

          <div className="card">
            <h2>Published &amp; Draft Pages ({pages.length})</h2>
            <div role="region" tabIndex={0} aria-label="Published & Draft Pages" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Published & Draft Pages">
              <thead>
                <tr><th scope="col">Title</th><th scope="col">Category</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
              </thead>
              <tbody>
                {pages.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <strong>{p.title}</strong>
                      {p.summary && <div className="muted" style={{ fontSize: '.82rem' }}>{p.summary}</div>}
                    </td>
                    <td><span className="badge neutral">{p.category}</span></td>
                    <td><span className={`badge ${p.is_public ? 'active' : 'disabled'}`}>{p.is_public ? 'Public' : 'Hidden'}</span></td>
                    <td>
                      <RowActions label={`More actions for page ${p.title}`}>
                        <button type="button" className="btn sm" aria-label={`Edit page ${p.title}`} onClick={() => openPage(p)}>Edit</button>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete page ${p.title}`}
                          onClick={async () => {
                            if (!(await confirmAction(`Delete page "${p.title}"?`))) return;
                            await api(`/api/pages/${p.id}`, { method: 'DELETE' });
                            await loadAll();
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
      )}

      {tab === 'links' && (
        <>
          <CreatePanel label="+ Add Quick Link" editing={Boolean(editLinkId)} savedCount={links.length}>
            <div className="card">
              <h2 ref={linkHeadingRef} tabIndex={-1}>{editLinkId ? 'Edit Quick Link' : 'Add Quick Link'}</h2>
              <form onSubmit={saveLink}>
                <FormError error={linkError} fields={{ label: 'ql-lbl', url: 'ql-url', sort_order: 'ql-sort', description: 'ql-desc' }} />
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="ql-lbl">Button Label (required)</label>
                    <input id="ql-lbl" required placeholder="e.g. Pay Water Bill, Report Streetlight Outage" value={linkForm.label} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, label: value })); }} />
                    {getLinkTextWarnings(linkForm.label, { isStandaloneLabel: true }).map((w) => (
                      <div key={w} className="muted" role="status" style={{ color: 'var(--cd-amber-800)', fontSize: '.82rem', marginTop: '.25rem' }}>{w}</div>
                    ))}
                  </div>
                  <div className="field" style={{ flex: 2, minWidth: 220 }}>
                    <label htmlFor="ql-url">Target URL or Portal Path (required)</label>
                    <input id="ql-url" required placeholder="e.g. /permits or https://..." value={linkForm.url} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, url: value })); }} />
                  </div>
                  <div className="field" style={{ width: 90 }}>
                    <label htmlFor="ql-sort">Order</label>
                    <input id="ql-sort" type="number" value={linkForm.sort_order} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, sort_order: value })); }} />
                  </div>
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="ql-desc">Short Description (optional)</label>
                  <input id="ql-desc" value={linkForm.description} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, description: value })); }} />
                </div>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem', marginBottom: '.85rem' }}>
                  <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={linkForm.is_public} onChange={(e) => { const { checked } = e.target; setLinkForm((f) => ({ ...f, is_public: checked })); }} />
                  <span>Visible on Public Portal</span>
                </label>
                <div className="actions">
                  <BusyButton type="submit" className="btn primary" busy={busy}>
                    {busy ? 'Saving…' : (editLinkId ? 'Save Link' : 'Add Quick Link')}
                  </BusyButton>
                  {editLinkId && (
                    <button type="button" className="btn" onClick={() => { setEditLinkId(null); setLinkForm({ ...EMPTY_LINK }); }}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </div>
          </CreatePanel>

          <div className="card">
            <h2>Quick Links ({links.length})</h2>
            <div role="region" tabIndex={0} aria-label="Quick Links" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Quick Links">
              <thead>
                <tr><th scope="col">Label</th><th scope="col">URL</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
              </thead>
              <tbody>
                {links.map((l) => (
                  <tr key={l.id}>
                    <td>
                      <strong>{l.label}</strong>
                      {l.description && <div className="muted" style={{ fontSize: '.82rem' }}>{l.description}</div>}
                    </td>
                    <td className="muted" style={{ fontSize: '.84rem' }}>{l.url}</td>
                    <td><span className={`badge ${l.is_public ? 'active' : 'disabled'}`}>{l.is_public ? 'Public' : 'Hidden'}</span></td>
                    <td>
                      <RowActions label={`More actions for quick link ${l.label}`}>
                        <button type="button" className="btn sm" aria-label={`Edit quick link ${l.label}`} onClick={() => openLink(l)}>Edit</button>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete quick link ${l.label}`}
                          onClick={async () => {
                            if (!(await confirmAction(`Delete quick link "${l.label}"?`))) return;
                            await api(`/api/pages/quick-links/${l.id}`, { method: 'DELETE' });
                            await loadAll();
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
      )}
    </section>
  );
}
