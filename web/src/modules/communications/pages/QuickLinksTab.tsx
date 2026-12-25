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
import type { QuickLink } from '../types.js';
import type { LinkDraft } from './PagesManagePage.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import { api } from '../../../core/api.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import { getLinkTextWarnings } from '../../../core/a11y.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import RowActions from '../../../core/RowActions.jsx';

interface QuickLinksTabProps {
  editLinkId: number | null;
  links: QuickLink[];
  linkHeadingRef: Ref<HTMLHeadingElement>;
  saveLink: FormEventHandler<HTMLFormElement>;
  linkError: unknown;
  linkForm: LinkDraft;
  setLinkForm: Dispatch<SetStateAction<LinkDraft>>;
  busy: boolean;
  setEditLinkId: (id: number | null) => void;
  EMPTY_LINK: LinkDraft;
  openLink: (link: QuickLink) => void;
  loadAll: () => unknown;
}

export default function QuickLinksTab({
  editLinkId,
  links,
  linkHeadingRef,
  saveLink,
  linkError,
  linkForm,
  setLinkForm,
  busy,
  setEditLinkId,
  EMPTY_LINK,
  openLink,
  loadAll,
}: QuickLinksTabProps) {
  return (
    <>
      <CreatePanel label="+ Add Quick Link" editing={Boolean(editLinkId)} savedCount={links.length}>
        <div className="card">
          <h2 ref={linkHeadingRef} tabIndex={-1}>{editLinkId ? 'Edit Quick Link' : 'Add Quick Link'}</h2>
          <form onSubmit={saveLink}>
            <FormError error={linkError} fields={{ label: 'ql-lbl', url: 'ql-url', sort_order: 'ql-sort', description: 'ql-desc' }} />
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="ql-lbl">Button Label (required)</label>
                <input id="ql-lbl" required placeholder="e.g. Pay Water Bill, Report Streetlight Outage" value={linkForm.label} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, label: value })); }} />
                {getLinkTextWarnings(linkForm.label, { isStandaloneLabel: true }).map((w) => (
                  <div key={w} className="muted text-warn subtitle" role="status">{w}</div>
                ))}
              </div>
              <div className="field field-main">
                <label htmlFor="ql-url">Target URL or Portal Path (required)</label>
                <input id="ql-url" required placeholder="e.g. /permits or https://..." value={linkForm.url} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, url: value })); }} />
              </div>
              <div className="field input-xs">
                <label htmlFor="ql-sort">Order</label>
                <input id="ql-sort" type="number" value={linkForm.sort_order} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="ql-desc">Short Description (optional)</label>
              <input id="ql-desc" value={linkForm.description} onChange={(e) => { const { value } = e.target; setLinkForm((f) => ({ ...f, description: value })); }} />
            </div>
            <label className="check-option gap-below">
              <input type="checkbox" className="keep-size" checked={linkForm.is_public} onChange={(e) => { const { checked } = e.target; setLinkForm((f) => ({ ...f, is_public: checked })); }} />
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
        <div role="region" tabIndex={0} aria-label="Quick Links" className="scroll-x">
        <DataTable aria-label="Quick Links">
          <thead>
            <tr><th scope="col">Label</th><th scope="col">URL</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
          </thead>
          <tbody>
            {links.map((l) => (
              <tr key={l.id}>
                <td>
                  <strong>{l.label}</strong>
                  {l.description && <div className="muted small-text">{l.description}</div>}
                </td>
                <td className="muted small-text">{l.url}</td>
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
  );
}
