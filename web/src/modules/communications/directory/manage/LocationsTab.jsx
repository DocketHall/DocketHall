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
import { changedFields } from '../../../../core/formFields.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_LOCATION, LOCATION_CATEGORIES, withCurrent, locationPayload } from './constants.js';

export default function LocationsTab({ vm }) {
  const { editLocId, locations, locHeadingRef, setLocationError, locForm, setBusy, openedRef, showToast, setLocForm, setEditLocId, loadAll, locationError, busy, loadError, openLocation } = vm;
  return (
    <>
      <CreatePanel label="+ Add Location" editing={Boolean(editLocId)} savedCount={locations.length}>
        <div className="card">
          <h2 ref={locHeadingRef} tabIndex={-1}>{editLocId ? 'Edit Location / Park' : 'Add City Location, Park, or Trail'}</h2>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setLocationError(null);
              if (!locForm.name.trim()) return;
              setBusy(true);
              try {
                const payload = locationPayload(locForm);
                if (editLocId) {
                  await api(`/api/directory/locations/${editLocId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, locationPayload(openedRef.current.location))) });
                  showToast('Location updated', 'ok');
                } else {
                  await api('/api/directory/locations', { method: 'POST', body: JSON.stringify(payload) });
                  showToast('Location added', 'ok');
                }
                setLocForm({ ...EMPTY_LOCATION });
                setEditLocId(null);
                await loadAll();
              } catch (err) {
                setLocationError(err);
              } finally {
                setBusy(false);
              }
            }}
          >
            <FormError error={locationError} fields={{ name: 'loc-name', category: 'loc-cat', sort_order: 'loc-sort', address: 'loc-addr', hours: 'loc-hours', phone: 'loc-phone', email: 'loc-email', website_url: 'loc-url', latitude: 'loc-lat', longitude: 'loc-lng', amenities: 'loc-amenities', description: 'loc-desc' }} />
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="loc-name">Location Name (required)</label>
                <input id="loc-name" required placeholder="e.g. Lakeside Park & Trailhead" value={locForm.name} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, name: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="loc-cat">Category</label>
                <select id="loc-cat" value={locForm.category} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, category: value })); }}>
                  {withCurrent(LOCATION_CATEGORIES, locForm.category).map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <div className="field" style={{ width: 90 }}>
                <label htmlFor="loc-sort">Order</label>
                <input id="loc-sort" type="number" value={locForm.sort_order} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="loc-addr">Address</label>
                <input id="loc-addr" placeholder="e.g. 450 Lakeshore Drive" value={locForm.address} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, address: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="loc-hours">Hours</label>
                <input id="loc-hours" placeholder="e.g. Daily 6am–10pm" value={locForm.hours} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, hours: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="loc-phone">Phone</label>
                <input id="loc-phone" value={locForm.phone} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, phone: value })); }} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="loc-email">Email</label>
                <input id="loc-email" type="email" autoComplete="email" value={locForm.email} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, email: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 200 }}>
                <label htmlFor="loc-url">Website URL (https://...)</label>
                <input id="loc-url" placeholder="https://example.com" value={locForm.website_url} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, website_url: value })); }} />
              </div>
              <div className="field" style={{ width: 130 }}>
                <label htmlFor="loc-lat">Latitude</label>
                <input id="loc-lat" type="number" step="any" min={-90} max={90} value={locForm.latitude ?? ''} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, latitude: value })); }} />
              </div>
              <div className="field" style={{ width: 130 }}>
                <label htmlFor="loc-lng">Longitude</label>
                <input id="loc-lng" type="number" step="any" min={-180} max={180} value={locForm.longitude ?? ''} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, longitude: value })); }} />
              </div>
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="loc-amenities">Amenities (comma-separated)</label>
              <input id="loc-amenities" placeholder="e.g. Playground, Boat Launch, Restrooms, Paved ADA Trail" value={locForm.amenities} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, amenities: value })); }} />
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="loc-desc">Description</label>
              <textarea id="loc-desc" rows={2} value={locForm.description} onChange={(e) => { const { value } = e.target; setLocForm((f) => ({ ...f, description: value })); }} />
            </div>
            <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={locForm.ada_accessible} onChange={(e) => { const { checked } = e.target; setLocForm((f) => ({ ...f, ada_accessible: checked })); }} />
                <span>ADA Accessible</span>
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={locForm.is_public} onChange={(e) => { const { checked } = e.target; setLocForm((f) => ({ ...f, is_public: checked })); }} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={busy}>
                {busy ? 'Saving…' : (editLocId ? 'Save Location' : 'Add Location')}
              </BusyButton>
              {editLocId && (
                <button type="button" className="btn" onClick={() => { setEditLocId(null); setLocForm({ ...EMPTY_LOCATION }); }}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>Locations &amp; Parks ({locations.length})</h2>
        {loadError && locations.length === 0 ? null : locations.length === 0 ? (
          <EmptyState>No locations yet.</EmptyState>
        ) : (
          <div role="region" aria-label="Locations & Parks" tabIndex={0} style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Locations & Parks">
            <thead>
              <tr><th scope="col">Location</th><th scope="col">Category</th><th scope="col">Address &amp; Hours</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
            </thead>
            <tbody>
              {locations.map((loc) => (
                <tr key={loc.id}>
                  <td>
                    <strong>{loc.name}</strong>
                    {loc.ada_accessible && <> <span className="badge active">ADA</span></>}
                    {loc.amenities && <div className="muted" style={{ fontSize: '.8rem' }}>{loc.amenities}</div>}
                  </td>
                  <td><span className="badge neutral">{loc.category}</span></td>
                  <td>
                    <div>{loc.address || '—'}</div>
                    {loc.hours && <div className="muted" style={{ fontSize: '.8rem' }}>{loc.hours}</div>}
                  </td>
                  <td><span className={`badge ${loc.is_public ? 'active' : 'disabled'}`}>{loc.is_public ? 'Public' : 'Hidden'}</span></td>
                  <td>
                    <RowActions label={`More actions for location ${loc.name}`}>
                      <button type="button" className="btn sm" aria-label={`Edit location ${loc.name}`} onClick={() => openLocation(loc)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete location ${loc.name}`}
                        onClick={async () => {
                          if (!(await confirmAction(`Delete location "${loc.name}"?`))) return;
                          await api(`/api/directory/locations/${loc.id}`, { method: 'DELETE' });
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
