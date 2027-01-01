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

import DataTable from '../../../../core/DataTable.jsx';
import Field from '../../../../core/Field.jsx';
import Tag from '../../../../core/Tag.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { api } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import { safeHttpUrl } from '../../../../core/safeUrl.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import { formPayload } from '../../../../core/formFields.js';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_RESOURCE, RESOURCE_CATEGORIES, withCurrent, type ResourceDraft } from './constants.js';
import type { CommunityResource } from '../../types.js';
import { useOpenRow, useRowForm } from '../../rowForm.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

const payloadOf = (values: ResourceDraft) => {
  const payload = formPayload(EMPTY_RESOURCE, values);
  return { ...payload, category: payload.category || EMPTY_RESOURCE.category };
};

export default function ResourcesTab({ resources, loadError }: { resources: CommunityResource[]; loadError: string }) {
  const { row, open, close, headingRef } = useOpenRow('resource', resources);
  const form = useRowForm({
    path: '/api/directory/resources', area: '/api/directory', blank: EMPTY_RESOURCE, row, payloadOf, added: 'Resource added', updated: 'Resource updated', onClose: close,
  });
  return (
    <>
      <CreatePanel label="+ Add Business or Resource" editing={Boolean(row)} savedCount={resources.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Local Business / Community Resource' : 'Add Local Business or Community Resource'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <Field label="Business or Organization Name" className="field-main" required>
                <input id="res-name" placeholder="e.g. Lakeview Hardware & Supply" {...form.register('name')} />
              </Field>
              <div className="field field-md">
                <label htmlFor="res-cat">Category</label>
                <select id="res-cat" {...form.register('category')}>
                  {withCurrent(RESOURCE_CATEGORIES, row?.category ?? '').map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              </div>
              <div className="field input-xs">
                <label htmlFor="res-sort">Order</label>
                <input id="res-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="res-desc">Description</label>
              <textarea id="res-desc" rows={2} placeholder="Services offered, who they serve, or helpful notes..." {...form.register('description')} />
            </div>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="res-addr">Street Address</label>
                <input id="res-addr" placeholder="e.g. 214 Main Street" {...form.register('address')} />
              </div>
              <div className="field field-sm">
                <label htmlFor="res-phone">Phone</label>
                <input id="res-phone" {...form.register('phone')} />
              </div>
              <div className="field field-md">
                <label htmlFor="res-email">Email</label>
                <input id="res-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('email')} />
              </div>
            </div>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="res-url">Website URL (https://...)</label>
                <input id="res-url" placeholder="https://example.com" {...form.register('website_url')} />
              </div>
              <div className="field field-md">
                <label htmlFor="res-hours">Hours</label>
                <input id="res-hours" placeholder="e.g. Mon–Sat 8am–6pm" {...form.register('hours')} />
              </div>
            </div>
            <div className="cluster-section">
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_featured')} />
                <span>Featured on Public Portal</span>
              </label>
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_public')} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save Resource' : 'Add Resource')}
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
        <h2>Local Businesses &amp; Community Resources ({resources.length})</h2>
        {loadError && resources.length === 0 ? null : resources.length === 0 ? (
          <EmptyState>No local businesses or community resources added yet.</EmptyState>
        ) : (
          <div role="region" aria-label="Local Businesses & Community Resources" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Local Businesses & Community Resources">
            <thead>
              <tr><th scope="col">Name &amp; Details</th><th scope="col">Category</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
            </thead>
            <tbody>
              {resources.map((r) => (
                <tr key={r.id}>
                  <td>
                    <strong>{r.name}</strong>
                    {r.is_featured && <Tag className="gap-left">Featured</Tag>}
                    {r.description && <div className="muted small-text">{r.description}</div>}
                    {r.address && <div className="muted small-text">{r.address}</div>}
                  </td>
                  <td><Tag>{r.category}</Tag></td>
                  <td className="small-text">
                    {r.phone && <div>{r.phone}</div>}
                    {r.email && <div>{r.email}</div>}
                    {safeHttpUrl(r.website_url) && <div><a href={safeHttpUrl(r.website_url)} target="_blank" rel="noreferrer">Website<span className="sr-only"> (opens in new tab)</span></a></div>}
                  </td>
                  <td><Tag tone={r.is_public ? 'ok' : 'danger'}>{r.is_public ? 'Public' : 'Hidden'}</Tag></td>
                  <td>
                    <RowActions label={`More actions for resource ${r.name}`}>
                      <button type="button" className="btn sm" aria-label={`Edit resource ${r.name}`} onClick={() => open(r)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete resource ${r.name}`}
                        onClick={async () => {
                          await api(`/api/directory/resources/${r.id}`, { method: 'DELETE' });
                          await refresh('/api/directory');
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
        )}
      </div>
    </>
  );
}
