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

import React, { type Dispatch, type FormEventHandler, type Ref, type SetStateAction } from 'react';
import type { CityPage } from '../types.js';
import type { PageDraft } from './PagesManagePage.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import { api } from '../../../core/api.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import RichTextEditor from '../../../core/RichTextEditor.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import RowActions from '../../../core/RowActions.jsx';

interface InfoPagesTabProps {
  editPageId: number | null;
  pages: CityPage[];
  pageHeadingRef: Ref<HTMLHeadingElement>;
  savePage: FormEventHandler<HTMLFormElement>;
  pageError: unknown;
  pageForm: PageDraft;
  setPageForm: Dispatch<SetStateAction<PageDraft>>;
  busy: boolean;
  setEditPageId: (id: number | null) => void;
  EMPTY_PAGE: PageDraft;
  openPage: (page: CityPage) => void;
  loadAll: () => unknown;
}

export default function InfoPagesTab({
  editPageId,
  pages,
  pageHeadingRef,
  savePage,
  pageError,
  pageForm,
  setPageForm,
  busy,
  setEditPageId,
  EMPTY_PAGE,
  openPage,
  loadAll,
}: InfoPagesTabProps) {
  return (
    <>
      <CreatePanel label="+ Add Page" editing={Boolean(editPageId)} savedCount={pages.length}>
        <div className="card">
          <h2 ref={pageHeadingRef} tabIndex={-1}>{editPageId ? 'Edit Info Page' : 'Create City Info Page'}</h2>
          <form onSubmit={savePage}>
            <FormError error={pageError} fields={{ title: 'pg-title', category: 'pg-cat', sort_order: 'pg-sort', summary: 'pg-sum', body: 'pg-body' }} />
            <div className="row gap-below">
              <div className="field field-main">
                <label htmlFor="pg-title">Page Title (required)</label>
                <input id="pg-title" required placeholder="e.g. Trash & Recycling, Water Billing" value={pageForm.title} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, title: value })); }} />
              </div>
              <div className="field field-sm">
                <label htmlFor="pg-cat">Category</label>
                <input id="pg-cat" placeholder="e.g. City Services, Utilities" value={pageForm.category} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, category: value })); }} />
              </div>
              <div className="field input-xs">
                <label htmlFor="pg-sort">Order</label>
                <input id="pg-sort" type="number" value={pageForm.sort_order} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="pg-sum">Short Summary</label>
              <input id="pg-sum" value={pageForm.summary} onChange={(e) => { const { value } = e.target; setPageForm((f) => ({ ...f, summary: value })); }} />
            </div>
            <div className="gap-below">
              <RichTextEditor
                id="pg-body"
                label="Page Content (Rich Custom Formatting)"
                rows={8}
                value={pageForm.body}
                onChange={(next: string) => setPageForm((f) => ({ ...f, body: next }))}
                helpText="Supports headings, bold/italic, bullet/numbered lists, callout quotes, links, and dividers."
              />
            </div>
            <label className="check-option gap-below">
              <input type="checkbox" className="keep-size" checked={pageForm.is_public} onChange={(e) => { const { checked } = e.target; setPageForm((f) => ({ ...f, is_public: checked })); }} />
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
        <div role="region" tabIndex={0} aria-label="Published & Draft Pages" className="scroll-x">
        <DataTable aria-label="Published & Draft Pages">
          <thead>
            <tr><th scope="col">Title</th><th scope="col">Category</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
          </thead>
          <tbody>
            {pages.map((p) => (
              <tr key={p.id}>
                <td>
                  <strong>{p.title}</strong>
                  {p.summary && <div className="muted small-text">{p.summary}</div>}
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
  );
}
