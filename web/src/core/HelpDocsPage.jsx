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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { confirmAction } from './ConfirmDialog.jsx';
import { api, hasPermission } from './api.js';
import { DocketHallLogo } from './PublicChrome.jsx';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';
import { focusElement, useViewFocus } from './useViewFocus.js';
import HelpMarkdown, { guideSections, guideUrl } from './HelpMarkdown.jsx';
import { pushAppUrl } from './useUrlTab.js';
import { onLocationChange } from './router.js';
import { guardNavigation } from './unsavedChanges.js';
import { guidesForScreen, searchGuides, snippet } from './helpSearch.js';
import HelpFeedback from './HelpFeedback.jsx';
import HelpFeedbackSummary from './HelpFeedbackSummary.jsx';
import { useRecordMiss } from './helpFeedback.js';
import { usePageTitle } from './pageTitle.js';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';

const AUDIENCE_LABELS = {
  all: 'All Users',
  public: 'Residents / Public',
  council: 'Council Members',
  staff: 'Staff',
  admin: 'Administrators',
};

/** @type {{ slug: string, title: string, category: string, audience: string, sort_order: number | string,
 *   body: string, is_published: boolean }} */
const EMPTY_FORM = {
  slug: '',
  title: '',
  category: 'General',
  audience: 'all',
  sort_order: 100,
  body: '',
  is_published: true,
};

const slugInUrl = () => window.location.pathname.match(/^\/app\/(?:help|docs)\/([a-z0-9-]+)/)?.[1] || null;

export default function HelpDocsPage({ me }) {
  const canManage = hasPermission(me, 'settings.manage');
  const [docs, setDocs] = useState([]);
  const [selectedSlug, setSelectedSlug] = useState(slugInUrl);
  const headingRef = useRef(null);
  // The guide a link just asked for: its heading takes focus once it is on screen.
  const [opened, setOpened] = useState(null);
  const [search, setSearch] = useState('');
  // Set by a screen's "?" button: show the guides for that screen.
  const [screen, setScreen] = useState(() => new URLSearchParams(window.location.search).get('screen') || '');
  const [audienceFilter, setAudienceFilter] = useState('');
  const [editing, setEditing] = useState(false);
  const [editingGuide, setEditingGuide] = useState(null);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [form, setForm] = useState(EMPTY_FORM);
  const showToast = useToast();
  const editorRef = useViewFocus(editing ? `edit-${editingGuide?.slug ?? 'new'}` : '');

  const loadDocs = useCallback(async () => {
    const rows = await api('/api/docs');
    const list = Array.isArray(rows) ? rows : [];
    setDocs(list);
    setLoadError('');
  }, []);

  const retryLoad = useCallback(() => {
    loadDocs().catch(e => setLoadError(e.message));
  }, [loadDocs]);

  useEffect(() => { retryLoad(); }, [retryLoad]);

  const forScreen = useMemo(() => guidesForScreen(docs, screen), [docs, screen]);
  const filtered = useMemo(() => {
    const pool = forScreen.length && !search.trim() ? forScreen : docs;
    return searchGuides(pool.filter((d) => !audienceFilter || d.audience === audienceFilter), search);
  }, [docs, forScreen, search, audienceFilter]);

  useRecordMiss(search, docs.length ? filtered.length : 1);
  useResultAnnouncement(`${search}|${audienceFilter}`, docs.length ? countFound(filtered.length, 'guide') : null);

  const grouped = useMemo(() => {
    const map = new Map();
    for (const d of filtered) {
      const cat = d.category || 'General';
      if (!map.has(cat)) map.set(cat, []);
      map.get(cat).push(d);
    }
    return Array.from(map.entries());
  }, [filtered]);

  const selectedDoc = useMemo(
    () => docs.find(d => d.slug === selectedSlug) || filtered[0] || null,
    [docs, filtered, selectedSlug],
  );
  usePageTitle(editing ? (editingGuide ? `Edit: ${editingGuide.title}` : 'New Guide') : selectedDoc?.title);
  const sections = useMemo(() => guideSections(selectedDoc?.body), [selectedDoc]);

  useEffect(() => {
    const onRoute = () => { setSelectedSlug(slugInUrl()); setEditing(false); };
    return onLocationChange(onRoute, { app: true });
  }, []);

  const openGuide = (slug, anchor) => {
    setEditing(false);
    pushAppUrl(guideUrl(slug, anchor));
    setSelectedSlug(slug);
    setOpened({ slug, anchor });
  };

  // A half-written guide is lost when another one opens or the editor closes.
  const askThenOpen = (slug, anchor) => guardNavigation(() => openGuide(slug, anchor));

  const shownSlug = selectedDoc?.slug;
  // A link to a heading, followed or loaded directly: the guide has to render before it can scroll.
  useEffect(() => {
    if (!shownSlug || editing) return;
    const anchor = opened?.anchor || window.location.hash.slice(1);
    const target = anchor ? document.getElementById(anchor) : null;
    if (target) {
      target.scrollIntoView?.();
      focusElement(target);
    } else if (opened) {
      focusElement(headingRef.current);
    }
  }, [shownSlug, opened, editing]);

  const startNew = () => {
    setSaveError(null);
    setForm({ ...EMPTY_FORM });
    setEditingGuide(null);
    setEditing(true);
  };

  const startEdit = (doc) => {
    setSaveError(null);
    setForm({
      slug: doc.slug || '',
      title: doc.title || '',
      category: doc.category || 'General',
      audience: doc.audience || 'all',
      sort_order: doc.sort_order ?? 100,
      body: doc.body || '',
      is_published: doc.is_published !== false,
    });
    setEditingGuide(doc);
    setEditing(true);
  };

  const [saveError, setSaveError] = useState(null);
  const handleSave = async (e) => {
    e.preventDefault();
    setSaveError(null);
    if (saving) return;
    setSaving(true);
    try {
      const payload = {
        ...form,
        sort_order: String(form.sort_order).trim() === '' ? 100 : Number(form.sort_order),
      };
      const saved = editingGuide
        ? await api(`/api/docs/${editingGuide.slug}`, { method: 'PUT', body: JSON.stringify(payload) })
        : await api('/api/docs', { method: 'POST', body: JSON.stringify(payload) });
      showToast('Documentation saved', 'ok');
      setEditing(false);
      await loadDocs();
      if (saved?.slug) openGuide(saved.slug);
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  };

  // For a city's own guide this deletes it; for a built-in one it puts the shipped text back.
  const handleRemove = async (doc) => {
    const revert = doc.source === 'customized';
    const ok = await confirmAction(revert
      ? { message: `Replace your version of "${doc.title}" with the built-in guide? Your changes are deleted.`, confirmLabel: 'Revert', danger: true }
      : { message: `Delete "${doc.title}"?`, confirmLabel: 'Delete', danger: true });
    if (!ok) return;
    try {
      await api(`/api/docs/${doc.slug}`, { method: 'DELETE' });
      showToast(revert ? 'Built-in guide restored' : 'Documentation deleted', 'ok');
      setEditing(false);
      if (!revert) {
        pushAppUrl('/app/help', { replace: true });
        setSelectedSlug(null);
      }
      await loadDocs();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  return (
    <section id="section-help">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <div>
          <h1 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '.5rem' }}>
            <DocketHallLogo size={28} />
            <span>Help &amp; Docs</span>
          </h1>
          <p className="muted" style={{ margin: '.25rem 0 0' }}>
            Instructions for using DocketHall across roles and modules.
          </p>
        </div>
        {canManage && !editing && (
          <button type="button" className="btn primary" onClick={startNew}>
            + New Guide
          </button>
        )}
      </div>

      <div className="help-split-layout">
        <div className="card help-index" style={{ marginBottom: 0 }}>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <input
              aria-label="Search help guides"
              placeholder="Search guides…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="field" style={{ marginBottom: '.85rem' }}>
            <select aria-label="Filter help topics by audience" value={audienceFilter} onChange={(e) => setAudienceFilter(e.target.value)}>
              <option value="">All Audiences</option>
              {Object.entries(AUDIENCE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </div>

          {screen && docs.length > 0 && (
            <p className="muted" style={{ marginTop: 0 }}>
              {forScreen.length ? 'Showing help for the screen you came from. ' : 'No guide covers that screen yet. '}
              <button type="button" className="link-btn" onClick={() => setScreen('')}>Show all guides</button>
            </p>
          )}

          {loadError ? (
            <div role="alert" className="error-msg">
              Could not load the guides: {loadError}{' '}
              <button type="button" className="btn sm" onClick={retryLoad}>Try Again</button>
            </div>
          ) : !grouped.length ? (
            <p className="muted" style={{ margin: 0 }}>No matching guides.</p>
          ) : grouped.map(([cat, list]) => (
            <div key={cat} style={{ marginBottom: '.85rem' }}>
              <div style={{ fontSize: '.74rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.05em', color: 'var(--cd-ink-muted)', marginBottom: '.35rem' }}>
                {cat}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
                {list.map((d) => {
                  const active = !editing && selectedDoc?.slug === d.slug;
                  return (
                    <button
                      key={d.slug}
                      type="button"
                      aria-current={active ? 'page' : undefined}
                      onClick={() => askThenOpen(d.slug)}
                      style={{
                        textAlign: 'left',
                        border: 0,
                        borderRadius: 6,
                        padding: '.45rem .6rem',
                        cursor: 'pointer',
                        background: active ? 'var(--cd-tint)' : 'transparent',
                        color: active ? 'var(--cd-slate-800)' : 'var(--cd-ink)',
                        fontWeight: active ? 600 : 400,
                        fontSize: '.9rem',
                      }}
                    >
                      {d.title}
                      {!d.is_published && <span className="badge draft" style={{ marginLeft: 6 }}>Draft</span>}
                      {search.trim() && <span className="help-snippet">{snippet(d, search)}</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
          {canManage && <HelpFeedbackSummary />}
        </div>

        <div className="card" style={{ marginBottom: 0 }}>
          {editing ? (
            <form onSubmit={handleSave}>
              <FormError error={saveError} fields={{ title: 'doc-title', category: 'doc-category', audience: 'doc-audience', slug: 'doc-slug', sort_order: 'doc-order', body: 'doc-body' }} />
              <h2 ref={editorRef} style={{ marginTop: 0 }}>{editingGuide ? 'Edit Guide' : 'New Guide'}</h2>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 2, minWidth: 220 }}>
                  <label htmlFor="doc-title">Title<RequiredMark /></label>
                  <input
                    id="doc-title"
                    required
                    value={form.title}
                    onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, title: value })); }}
                  />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="doc-category">Category</label>
                  <input
                    id="doc-category"
                    value={form.category}
                    onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, category: value })); }}
                  />
                </div>
              </div>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 160 }}>
                  <label htmlFor="doc-audience">Audience</label>
                  <select
                    id="doc-audience"
                    value={form.audience}
                    onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, audience: value })); }}
                  >
                    {Object.entries(AUDIENCE_LABELS).map(([k, v]) => (
                      <option key={k} value={k}>{v}</option>
                    ))}
                  </select>
                </div>
                <div className="field" style={{ flex: 1, minWidth: 150 }}>
                  <label htmlFor="doc-slug">Slug (optional)</label>
                  <input
                    id="doc-slug"
                    placeholder="auto-generated"
                    disabled={Boolean(editingGuide) && editingGuide.source !== 'city'}
                    value={form.slug}
                    onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, slug: value })); }}
                  />
                </div>
                <div className="field" style={{ width: 110 }}>
                  <label htmlFor="doc-order">Order</label>
                  <input
                    id="doc-order"
                    type="number"
                    value={form.sort_order}
                    onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, sort_order: value })); }}
                  />
                </div>
              </div>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="doc-body">Content (Markdown: ## headings, lists, tables, **bold**, [links](https://...), [another guide](guide-slug.md))</label>
                <textarea
                  id="doc-body"
                  rows={14}
                  value={form.body}
                  onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, body: value })); }}
                />
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: '1rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={form.is_published}
                  onChange={(e) => { const { checked } = e.target; setForm(f => ({ ...f, is_published: checked })); }}
                />
                <span>Published</span>
              </label>
              <div className="actions">
                <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Saving…' : 'Save Guide'}</BusyButton>
                <button type="button" className="btn" onClick={() => guardNavigation(() => setEditing(false))}>Cancel</button>
              </div>
            </form>
          ) : selectedDoc ? (
            <article>
              <div className="between" style={{ marginBottom: '.75rem', borderBottom: '1px solid var(--cd-border)', paddingBottom: '.75rem' }}>
                <div>
                  <h2 ref={headingRef} style={{ margin: '0 0 .35rem', fontSize: '1.2rem' }}>{selectedDoc.title}</h2>
                  <div className="actions">
                    <span className="badge" style={{ background: 'var(--cd-tint)', color: 'var(--cd-slate-800)' }}>
                      {selectedDoc.category}
                    </span>
                    <span className="badge" style={{ background: 'var(--cd-slate-100)', color: 'var(--cd-slate-700)' }}>
                      {AUDIENCE_LABELS[selectedDoc.audience] || selectedDoc.audience}
                    </span>
                    {!selectedDoc.is_published && <span className="badge draft">Draft</span>}
                    {canManage && selectedDoc.source === 'customized' && <span className="badge neutral">Your city’s version</span>}
                  </div>
                </div>
                <div className="actions help-no-print">
                  <button type="button" className="btn sm" onClick={() => window.print()}>Print</button>
                  {canManage && (
                    <>
                      <button type="button" className="btn sm" onClick={() => startEdit(selectedDoc)}>Edit</button>
                      {selectedDoc.source === 'customized' && (
                        <button type="button" className="btn sm danger" onClick={() => handleRemove(selectedDoc)}>Revert to built-in</button>
                      )}
                      {selectedDoc.source === 'city' && (
                        <button type="button" className="btn sm danger" onClick={() => handleRemove(selectedDoc)}>Delete</button>
                      )}
                    </>
                  )}
                </div>
              </div>
              {canManage && selectedDoc.builtin_changed && (
                <p role="note" className="help-changed">
                  The built-in guide has changed since your city edited it. Revert to read the new text, or edit and save to keep yours.
                </p>
              )}
              {sections.length > 3 && (
                <nav className="help-toc help-no-print" aria-label="In this guide">
                  <strong>In this guide</strong>
                  <ul>
                    {sections.map((section) => (
                      <li key={section.id}>
                        <a
                          href={guideUrl(selectedDoc.slug, section.id)}
                          onClick={(e) => { e.preventDefault(); askThenOpen(selectedDoc.slug, section.id); }}
                        >
                          {section.title}
                        </a>
                      </li>
                    ))}
                  </ul>
                </nav>
              )}
              <HelpMarkdown body={selectedDoc.body} guides={docs} onOpenGuide={askThenOpen} />
              <HelpFeedback key={selectedDoc.slug} slug={selectedDoc.slug} />
            </article>
          ) : (
            <p className="muted" style={{ margin: 0 }}>Select a guide on the left to read.</p>
          )}
        </div>
      </div>
    </section>
  );
}
