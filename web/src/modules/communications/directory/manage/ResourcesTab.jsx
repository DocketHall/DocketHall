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

import { confirmAction } from '../../../../core/ConfirmDialog.jsx';
import DataTable from '../../../../core/DataTable.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { api } from '../../../../core/api.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import { safeHttpUrl } from '../../../../core/safeUrl.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_RESOURCE, RESOURCE_CATEGORIES, withCurrent } from './constants.js';

export default function ResourcesTab({ vm }) {
  const { editResourceId, resources, resourceHeadingRef, saveResource, resourceError, resourceForm, setResourceForm, busy, setEditResourceId, loadError, openResource, loadAll } = vm;
  return (
    <>
      <CreatePanel label="+ Add Business or Resource" editing={Boolean(editResourceId)} savedCount={resources.length}>
        <div className="card">
          <h2 ref={resourceHeadingRef} tabIndex={-1}>{editResourceId ? 'Edit Local Business / Community Resource' : 'Add Local Business or Community Resource'}</h2>
          <form onSubmit={saveResource}>
            <FormError error={resourceError} fields={{ name: 'res-name', category: 'res-cat', sort_order: 'res-sort', description: 'res-desc', address: 'res-addr', phone: 'res-phone', email: 'res-email', website_url: 'res-url', hours: 'res-hours' }} />
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="res-name">Business or Organization Name (required)</label>
                <input id="res-name" required placeholder="e.g. Lakeview Hardware & Supply" value={resourceForm.name} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, name: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="res-cat">Category</label>
                <select id="res-cat" value={resourceForm.category} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, category: value })); }}>
                  {withCurrent(RESOURCE_CATEGORIES, resourceForm.category).map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ width: 90 }}>
                <label htmlFor="res-sort">Order</label>
                <input id="res-sort" type="number" value={resourceForm.sort_order} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="res-desc">Description</label>
              <textarea id="res-desc" rows={2} placeholder="Services offered, who they serve, or helpful notes..." value={resourceForm.description} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, description: value })); }} />
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="res-addr">Street Address</label>
                <input id="res-addr" placeholder="e.g. 214 Main Street" value={resourceForm.address} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, address: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="res-phone">Phone</label>
                <input id="res-phone" value={resourceForm.phone} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, phone: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 170 }}>
                <label htmlFor="res-email">Email</label>
                <input id="res-email" type="email" autoComplete="email" value={resourceForm.email} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, email: value })); }} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 200 }}>
                <label htmlFor="res-url">Website URL (https://...)</label>
                <input id="res-url" placeholder="https://example.com" value={resourceForm.website_url} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, website_url: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="res-hours">Hours</label>
                <input id="res-hours" placeholder="e.g. Mon–Sat 8am–6pm" value={resourceForm.hours} onChange={(e) => { const { value } = e.target; setResourceForm((f) => ({ ...f, hours: value })); }} />
              </div>
            </div>
            <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={resourceForm.is_featured} onChange={(e) => { const { checked } = e.target; setResourceForm((f) => ({ ...f, is_featured: checked })); }} />
                <span>Featured on Public Portal</span>
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={resourceForm.is_public} onChange={(e) => { const { checked } = e.target; setResourceForm((f) => ({ ...f, is_public: checked })); }} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={busy}>
                {busy ? 'Saving…' : (editResourceId ? 'Save Resource' : 'Add Resource')}
              </BusyButton>
              {editResourceId && (
                <button type="button" className="btn" onClick={() => { setEditResourceId(null); setResourceForm({ ...EMPTY_RESOURCE }); }}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>Local Businesses &amp; Community Resources ({resources.length})</h2>
        {loadError && resources.length === 0 ? null : resources.length === 0 ? (
          <EmptyState>No local businesses or community resources added yet.</EmptyState>
        ) : (
          <div role="region" aria-label="Local Businesses & Community Resources" tabIndex={0} style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Local Businesses & Community Resources">
            <thead>
              <tr><th scope="col">Name &amp; Details</th><th scope="col">Category</th><th scope="col">Contact</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
            </thead>
            <tbody>
              {resources.map((r) => (
                <tr key={r.id}>
                  <td>
                    <strong>{r.name}</strong>
                    {r.is_featured && <span className="badge neutral" style={{ marginLeft: '.4rem' }}>Featured</span>}
                    {r.description && <div className="muted" style={{ fontSize: '.82rem' }}>{r.description}</div>}
                    {r.address && <div className="muted" style={{ fontSize: '.8rem' }}>{r.address}</div>}
                  </td>
                  <td><span className="badge neutral">{r.category}</span></td>
                  <td style={{ fontSize: '.84rem' }}>
                    {r.phone && <div>{r.phone}</div>}
                    {r.email && <div>{r.email}</div>}
                    {safeHttpUrl(r.website_url) && <div><a href={safeHttpUrl(r.website_url)} target="_blank" rel="noreferrer">Website<span className="sr-only"> (opens in new tab)</span></a></div>}
                  </td>
                  <td><span className={`badge ${r.is_public ? 'active' : 'disabled'}`}>{r.is_public ? 'Public' : 'Hidden'}</span></td>
                  <td>
                    <RowActions label={`More actions for resource ${r.name}`}>
                      <button type="button" className="btn sm" aria-label={`Edit resource ${r.name}`} onClick={() => openResource(r)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete resource ${r.name}`}
                        onClick={async () => {
                          if (!(await confirmAction(`Delete "${r.name}"?`))) return;
                          await api(`/api/directory/resources/${r.id}`, { method: 'DELETE' });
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
        )}
      </div>
    </>
  );
}
