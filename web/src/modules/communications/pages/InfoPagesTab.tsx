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
import Field from '../../../core/Field.jsx';
import Tag from '../../../core/Tag.jsx';
import type { CityPage } from '../types.js';
import { useOpenRow, useRowForm } from '../rowForm.js';
import DataTable from '../../../core/DataTable.jsx';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import CreatePanel from '../../../core/CreatePanel.jsx';
import { scrollBehavior } from '../../../core/a11y.js';
import { formPayload } from '../../../core/formFields.js';
import RichTextField from '../RichTextField.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import RowActions from '../../../core/RowActions.jsx';

/** A page as its form holds it: the order is text while it is typed. */
type PageDraft = Omit<CityPage, 'id' | 'slug' | 'sort_order'> & { sort_order: number | string };

const EMPTY_PAGE: PageDraft = {
  title: '',
  category: 'City Services',
  summary: '',
  body: '',
  sort_order: 0,
  is_public: true,
};

const payloadOf = (values: PageDraft) => {
  const payload = formPayload(EMPTY_PAGE, values);
  return { ...payload, category: payload.category || EMPTY_PAGE.category };
};

const toTop = () => window.scrollTo?.({ top: 0, behavior: scrollBehavior() });

export default function InfoPagesTab({ pages }: { pages: CityPage[] }) {
  const { row, open, close, headingRef } = useOpenRow('page', pages, toTop);
  const form = useRowForm({
    path: '/api/pages', area: '/api/pages', blank: EMPTY_PAGE, row, payloadOf, added: 'Page created', updated: 'Page updated', onClose: close,
  });
  return (
    <>
      <CreatePanel label="+ Add Page" editing={Boolean(row)} savedCount={pages.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Info Page' : 'Create City Info Page'}</h2>
          <Form of={form} fields={{ body: 'pg-body' }}>
            <div className="row gap-below">
              <Field label="Page Title" className="field-main" required>
                <input id="pg-title" placeholder="e.g. Trash & Recycling, Water Billing" {...form.register('title')} />
              </Field>
              <div className="field field-sm">
                <label htmlFor="pg-cat">Category</label>
                <input id="pg-cat" placeholder="e.g. City Services, Utilities" {...form.register('category')} />
              </div>
              <div className="field input-xs">
                <label htmlFor="pg-sort">Order</label>
                <input id="pg-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="pg-sum">Short Summary</label>
              <input id="pg-sum" {...form.register('summary')} />
            </div>
            <div className="gap-below">
              <RichTextField
                form={form}
                name="body"
                id="pg-body"
                label="Page Content (Rich Custom Formatting)"
                rows={8}
                helpText="Supports headings, bold/italic, bullet/numbered lists, callout quotes, links, and dividers."
              />
            </div>
            <label className="check-option gap-below">
              <input type="checkbox" className="keep-size" {...form.register('is_public')} />
              <span>Published on Public Portal</span>
            </label>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save Page' : 'Publish Page')}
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
                <td><Tag>{p.category}</Tag></td>
                <td><Tag tone={p.is_public ? 'ok' : 'danger'}>{p.is_public ? 'Public' : 'Hidden'}</Tag></td>
                <td>
                  <RowActions label={`More actions for page ${p.title}`}>
                    <button type="button" className="btn sm" aria-label={`Edit page ${p.title}`} onClick={() => open(p)}>Edit</button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Delete page ${p.title}`}
                      onClick={async () => {
                        await api(`/api/pages/${p.id}`, { method: 'DELETE' });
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
