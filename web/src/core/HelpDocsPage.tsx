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
import type { FormEvent } from 'react';
import type { GuideForm, HelpGuide } from './componentTypes.js';
import type { UserPayload } from './types.js';
import { confirmAction } from './ConfirmDialog.jsx';
import { api, hasPermission } from './api.js';
import { DocketHallLogo } from './PublicChrome.jsx';
import { useToast } from './toast.jsx';
import { focusElement, useViewFocus } from './useViewFocus.js';
import { guideUrl } from './HelpMarkdown.jsx';
import { pushAppUrl } from './useUrlTab.js';
import { onLocationChange } from './router.js';
import { guardNavigation } from './unsavedChanges.js';
import { guidesForScreen, searchGuides } from './helpSearch.js';
import HelpDocsArticle from './HelpDocsArticle.jsx';
import HelpDocsEditor from './HelpDocsEditor.jsx';
import HelpDocsIndex from './HelpDocsIndex.jsx';
import { useRecordMiss } from './helpFeedback.js';
import { usePageTitle } from './pageTitle.js';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';
import type { HelpGuideOut } from './apiTypes/index.js';

const EMPTY_FORM: GuideForm = {
  slug: '',
  title: '',
  category: 'General',
  audience: 'all',
  sort_order: 100,
  body: '',
  is_published: true,
};

const slugInUrl = () => window.location.pathname.match(/^\/app\/(?:help|docs)\/([a-z0-9-]+)/)?.[1] || null;

/** The fields of the editor, filled from an existing guide. */
function formFromGuide(doc: HelpGuide) {
  return {
    slug: doc.slug || '',
    title: doc.title || '',
    category: doc.category || 'General',
    audience: doc.audience || 'all',
    sort_order: doc.sort_order ?? 100,
    body: doc.body || '',
    is_published: doc.is_published !== false,
  };
}

function pageTitleFor(editing: boolean, editingGuide: HelpGuide | null, selectedDoc: HelpGuide | null) {
  if (!editing) return selectedDoc?.title;
  return editingGuide ? `Edit: ${editingGuide.title}` : 'New Guide';
}

/** Every guide this person may read, loaded when the page opens. */
function useGuideList() {
  const [docs, setDocs] = useState<HelpGuide[]>([]);
  const [loadError, setLoadError] = useState('');

  const loadDocs = useCallback(async () => {
    const rows = await api<HelpGuideOut[]>('/api/docs');
    const list: HelpGuide[] = Array.isArray(rows) ? rows : [];
    setDocs(list);
    setLoadError('');
  }, []);

  const retryLoad = useCallback(() => {
    loadDocs().catch((e: Error) => setLoadError(e.message));
  }, [loadDocs]);

  useEffect(() => { retryLoad(); }, [retryLoad]);

  return { docs, loadError, loadDocs, retryLoad };
}

/** The guides that match the screen, search and audience, also grouped by category. */
function useGuideSearch(docs: HelpGuide[], screen: string, search: string, audienceFilter: string) {
  const forScreen = useMemo(() => guidesForScreen(docs, screen), [docs, screen]);
  const filtered = useMemo<HelpGuide[]>(() => {
    const pool = forScreen.length && !search.trim() ? forScreen : docs;
    return searchGuides(pool.filter((d: HelpGuide) => !audienceFilter || d.audience === audienceFilter), search);
  }, [docs, forScreen, search, audienceFilter]);

  useRecordMiss(search, docs.length ? filtered.length : 1);
  useResultAnnouncement(`${search}|${audienceFilter}`, docs.length ? countFound(filtered.length, 'guide') : null);

  const grouped = useMemo(() => {
    const map = new Map<string, HelpGuide[]>();
    for (const d of filtered) {
      const cat = d.category || 'General';
      if (!map.has(cat)) map.set(cat, []);
      map.get(cat)!.push(d); // set above
    }
    return Array.from(map.entries());
  }, [filtered]);

  return { forScreen, filtered, grouped };
}

export default function HelpDocsPage({ me }: { me?: UserPayload | null }) {
  const canManage = hasPermission(me, 'settings.manage');
  const [selectedSlug, setSelectedSlug] = useState(slugInUrl);
  const headingRef = useRef<HTMLHeadingElement>(null);
  // The guide a link just asked for: its heading takes focus once it is on screen.
  const [opened, setOpened] = useState<{ slug: string; anchor?: string } | null>(null);
  const [search, setSearch] = useState('');
  // Set by a screen's "?" button: show the guides for that screen.
  const [screen, setScreen] = useState(() => new URLSearchParams(window.location.search).get('screen') || '');
  const [audienceFilter, setAudienceFilter] = useState('');
  const [editing, setEditing] = useState(false);
  const [editingGuide, setEditingGuide] = useState<HelpGuide | null>(null);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const showToast = useToast();
  const editorRef = useViewFocus(editing ? `edit-${editingGuide?.slug ?? 'new'}` : '');

  const { docs, loadError, loadDocs, retryLoad } = useGuideList();

  const { forScreen, filtered, grouped } = useGuideSearch(docs, screen, search, audienceFilter);

  const selectedDoc = useMemo(
    () => docs.find(d => d.slug === selectedSlug) || filtered[0] || null,
    [docs, filtered, selectedSlug],
  );
  usePageTitle(pageTitleFor(editing, editingGuide, selectedDoc));

  useEffect(() => {
    const onRoute = () => { setSelectedSlug(slugInUrl()); setEditing(false); };
    return onLocationChange(onRoute, { app: true });
  }, []);

  const openGuide = (slug: string, anchor?: string) => {
    setEditing(false);
    pushAppUrl(guideUrl(slug, anchor));
    setSelectedSlug(slug);
    setOpened({ slug, anchor });
  };

  // A half-written guide is lost when another one opens or the editor closes.
  const askThenOpen = (slug: string, anchor?: string) => guardNavigation(() => openGuide(slug, anchor));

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

  const startEdit = (doc: HelpGuide) => {
    setSaveError(null);
    setForm(formFromGuide(doc));
    setEditingGuide(doc);
    setEditing(true);
  };

  const [saveError, setSaveError] = useState<unknown>(null);
  const handleSave = async (e: FormEvent) => {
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
        ? await api<HelpGuideOut>(`/api/docs/${editingGuide.slug}`, { method: 'PUT', body: JSON.stringify(payload), opened: formFromGuide(editingGuide) })
        : await api<HelpGuideOut>('/api/docs', { method: 'POST', body: JSON.stringify(payload) });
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
  const handleRemove = async (doc: HelpGuide) => {
    const revert = doc.source === 'customized';
    const ok = await confirmAction(revert
      ? { title: `Replace your version of "${doc.title}" with the built-in guide?`, message: 'Your changes are deleted. This cannot be undone.', confirmLabel: 'Revert', danger: true }
      : { title: `Delete "${doc.title}"?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true });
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
      showToast((err as Error).message, 'error'); // api() throws errors
    }
  };

  return (
    <section id="section-help">
      <div className="between gap-below">
        <div>
          <h1 className="icon-row flush">
            <DocketHallLogo size={28} />
            <span>Help &amp; Docs</span>
          </h1>
          <p className="muted subtitle">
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
        <HelpDocsIndex
          search={search}
          onSearch={setSearch}
          audienceFilter={audienceFilter}
          onAudienceFilter={setAudienceFilter}
          audiences={[...new Set(docs.map((d) => d.audience))]}
          screen={screen}
          onShowAll={() => setScreen('')}
          hasGuides={docs.length > 0}
          hasScreenGuides={forScreen.length > 0}
          loadError={loadError}
          onRetry={retryLoad}
          grouped={grouped}
          activeSlug={editing ? undefined : selectedDoc?.slug}
          onOpenGuide={askThenOpen}
          canManage={canManage}
        />

        <div className="card flush-bottom">
          {editing ? (
            <HelpDocsEditor
              form={form}
              setForm={setForm}
              editingGuide={editingGuide}
              saving={saving}
              saveError={saveError}
              headingRef={editorRef}
              onSubmit={handleSave}
              onCancel={() => guardNavigation(() => setEditing(false))}
            />
          ) : selectedDoc ? (
            <HelpDocsArticle
              doc={selectedDoc}
              guides={docs}
              canManage={canManage}
              headingRef={headingRef}
              onEdit={startEdit}
              onRemove={handleRemove}
              onOpenGuide={askThenOpen}
            />
          ) : (
            <p className="muted flush">Select a guide on the left to read.</p>
          )}
        </div>
      </div>
    </section>
  );
}
