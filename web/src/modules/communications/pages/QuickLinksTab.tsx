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
import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import Tag from '../../../core/Tag.jsx';
import type { QuickLink } from '../types.js';
import { useOpenRow, useRowForm } from '../rowForm.js';
import DataTable from '../../../core/DataTable.jsx';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import { getLinkTextWarnings } from '../../../core/a11y.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import RowActions from '../../../core/RowActions.jsx';

/** A link as its form holds it: the order is text while it is typed. */
type LinkDraft = Omit<QuickLink, 'id' | 'sort_order'> & { sort_order: number | string };

const EMPTY_LINK: LinkDraft = {
  label: '',
  description: '',
  url: '',
  sort_order: 0,
  is_public: true,
};

export default function QuickLinksTab({ links }: { links: QuickLink[] }) {
  const { row, open, close, headingRef } = useOpenRow('link', links);
  const form = useRowForm({
    path: '/api/pages/quick-links', area: '/api/pages', blank: EMPTY_LINK, row, added: 'Quick link added', updated: 'Quick link updated', onClose: close,
  });
  const label = useWatch({ control: form.control, name: 'label' });
  return (
    <>
      <CreatePanel label="+ Add Quick Link" editing={Boolean(row)} savedCount={links.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Quick Link' : 'Add Quick Link'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="ql-lbl">Button Label<RequiredMark /></label>
                <input id="ql-lbl" required placeholder="e.g. Pay Water Bill, Report Streetlight Outage" {...form.register('label')} />
                {getLinkTextWarnings(label, { isStandaloneLabel: true }).map((w) => (
                  <div key={w} className="muted text-warn subtitle" role="status">{w}</div>
                ))}
              </div>
              <Field label="Target URL or Portal Path" className="field-main" required>
                <input id="ql-url" placeholder="e.g. /permits or https://..." {...form.register('url')} />
              </Field>
              <div className="field input-xs">
                <label htmlFor="ql-sort">Order</label>
                <input id="ql-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="ql-desc">Short Description (optional)</label>
              <input id="ql-desc" {...form.register('description')} />
            </div>
            <label className="check-option gap-below">
              <input type="checkbox" className="keep-size" {...form.register('is_public')} />
              <span>Visible on Public Portal</span>
            </label>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save Link' : 'Add Quick Link')}
              </BusyButton>
              {row && (
                <button type="button" className="btn" onClick={close}>
                  Cancel
                </button>
              )}
            </div>
          </Form>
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
                <td><Tag tone={l.is_public ? 'ok' : 'danger'}>{l.is_public ? 'Public' : 'Hidden'}</Tag></td>
                <td>
                  <RowActions label={`More actions for quick link ${l.label}`}>
                    <button type="button" className="btn sm" aria-label={`Edit quick link ${l.label}`} onClick={() => open(l)}>Edit</button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Delete quick link ${l.label}`}
                      onClick={async () => {
                        await api(`/api/pages/quick-links/${l.id}`, { method: 'DELETE' });
                        await refresh('/api/pages');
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
