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

import React, { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { api } from '../../../core/api.js';
import { changedFields, formPayload } from '../../../core/formFields.js';
import { scrollBehavior, handleTabListKeyDown } from '../../../core/a11y.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { useEditAddress } from '../../../core/useEditAddress.js';

const PAGES_TABS = ['pages', 'links'];
import BusyButton from '../../../core/BusyButton.jsx';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import InfoPagesTab from './InfoPagesTab.jsx';
import QuickLinksTab from './QuickLinksTab.jsx';
import type { CityPage, QuickLink } from '../types.js';

/** A record as its form holds it: the order is text while it is typed. */
type Draft<T> = Omit<T, 'id' | 'slug' | 'sort_order'> & { sort_order: number | string };
export type PageDraft = Draft<CityPage>;
export type LinkDraft = Draft<QuickLink>;

const EMPTY_PAGE: PageDraft = {
  title: '',
  category: 'City Services',
  summary: '',
  body: '',
  sort_order: 0,
  is_public: true,
};

const EMPTY_LINK: LinkDraft = {
  label: '',
  description: '',
  url: '',
  sort_order: 0,
  is_public: true,
};

export default function PagesManagePage({ initialTab = '' }: { initialTab?: string }) {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useUrlTab('pages-manage', PAGES_TABS, 'pages', initialTab);
  const [pages, setPages] = useState<CityPage[]>([]);
  const [links, setLinks] = useState<QuickLink[]>([]);

  const [pageForm, setPageForm] = useState<PageDraft>({ ...EMPTY_PAGE });
  const [editPageId, setEditPageId] = useState<number | null>(null);
  const pageHeadingRef = useViewFocus(editPageId);
  const [pageError, setPageError] = useState<unknown>(null);
  useEffect(() => { setPageError(null); }, [editPageId]);

  const [linkForm, setLinkForm] = useState<LinkDraft>({ ...EMPTY_LINK });
  const [editLinkId, setEditLinkId] = useState<number | null>(null);
  const linkHeadingRef = useViewFocus(editLinkId);
  const [linkError, setLinkError] = useState<unknown>(null);
  useEffect(() => { setLinkError(null); }, [editLinkId]);

  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  // The records as they were opened, so that saving sends only what was changed.
  const openedRef = useRef<{ page: CityPage | null; link: QuickLink | null }>({ page: null, link: null });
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

  const openPage = (row: CityPage) => { openedRef.current.page = row; setEditPageId(row.id); setPageForm({ ...row }); window.scrollTo?.({ top: 0, behavior: scrollBehavior() }); };
  useEditAddress('page', {
    rows: pages, editingId: editPageId, open: openPage,
    close: () => { setEditPageId(null); setPageForm({ ...EMPTY_PAGE }); },
  });
  const openLink = (row: QuickLink) => { openedRef.current.link = row; setEditLinkId(row.id); setLinkForm({ ...row }); };
  useEditAddress('link', {
    rows: links, editingId: editLinkId, open: openLink,
    close: () => { setEditLinkId(null); setLinkForm({ ...EMPTY_LINK }); },
  });

  const savePage = async (e: FormEvent) => {
    e.preventDefault();
    setPageError(null);
    if (!pageForm.title.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_PAGE, pageForm);
      payload.category = payload.category || 'City Services';
      if (editPageId) {
        await api(`/api/pages/${editPageId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_PAGE, openedRef.current.page! /* kept when it was opened */))) });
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

  const saveLink = async (e: FormEvent) => {
    e.preventDefault();
    setLinkError(null);
    if (!linkForm.label.trim() || !linkForm.url.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_LINK, linkForm);
      if (editLinkId) {
        await api(`/api/pages/quick-links/${editLinkId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_LINK, openedRef.current.link! /* kept when it was opened */))) });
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

  // Keyed by tab, which the address decides.
  usePageTitle(({ pages: 'Info Pages', links: 'Quick Links' } as Record<string, string>)[tab]);

  return (
    <section ref={keepRef} id="section-pages-manage">
      <div className="between gap-below">
        <h1 className="flush">City Pages &amp; Quick Links</h1>
        <div className="actions">
          <BusyButton
            type="button"
            className="btn sm"
            busy={busy}
            onClick={async () => {
              if (!(await confirmAction({
                title: 'Add the legal and accessibility pages?',
                message: 'This adds a hidden draft of each one that you do not have yet. Pages you already have stay as they are.',
                confirmLabel: 'Add Drafts',
              }))) return;
              setBusy(true);
              try {
                const res = await api('/api/pages/seed-legal-templates', { method: 'POST' });
                showToast(
                  res.created?.length
                    ? `Created ${res.created.length} hidden draft ${res.created.length === 1 ? 'page' : 'pages'}. Review each one, then publish it.`
                    : 'All legal & accessibility pages already exist',
                  'ok',
                );
                await loadAll();
              } catch (err) {
                showToast((err as Error /* api() throws nothing else */).message, 'error');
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
        <InfoPagesTab
          editPageId={editPageId}
          pages={pages}
          pageHeadingRef={pageHeadingRef}
          savePage={savePage}
          pageError={pageError}
          pageForm={pageForm}
          setPageForm={setPageForm}
          busy={busy}
          setEditPageId={setEditPageId}
          EMPTY_PAGE={EMPTY_PAGE}
          openPage={openPage}
          loadAll={loadAll}
        />
      )}

      {tab === 'links' && (
        <QuickLinksTab
          editLinkId={editLinkId}
          links={links}
          linkHeadingRef={linkHeadingRef}
          saveLink={saveLink}
          linkError={linkError}
          linkForm={linkForm}
          setLinkForm={setLinkForm}
          busy={busy}
          setEditLinkId={setEditLinkId}
          EMPTY_LINK={EMPTY_LINK}
          openLink={openLink}
          loadAll={loadAll}
        />
      )}
    </section>
  );
}
