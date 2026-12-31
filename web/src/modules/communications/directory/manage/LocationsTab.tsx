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
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_LOCATION, LOCATION_CATEGORIES, withCurrent, locationPayload } from './constants.js';
import type { CityLocation } from '../../types.js';
import { useOpenRow, useRowForm } from '../../rowForm.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

export default function LocationsTab({ locations, loadError }: { locations: CityLocation[]; loadError: string }) {
  const { row, open, close, headingRef } = useOpenRow('location', locations);
  const form = useRowForm({
    path: '/api/directory/locations', area: '/api/directory', blank: EMPTY_LOCATION, row, payloadOf: locationPayload, added: 'Location added', updated: 'Location updated', onClose: close,
  });
  return (
    <>
      <CreatePanel label="+ Add Location" editing={Boolean(row)} savedCount={locations.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Location / Park' : 'Add City Location, Park, or Trail'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <Field label="Location Name" className="field-main" required>
                <input id="loc-name" placeholder="e.g. Lakeside Park & Trailhead" {...form.register('name')} />
              </Field>
              <div className="field field-sm">
                <label htmlFor="loc-cat">Category</label>
                <select id="loc-cat" {...form.register('category')}>
                  {withCurrent(LOCATION_CATEGORIES, row?.category ?? '').map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <div className="field input-xs">
                <label htmlFor="loc-sort">Order</label>
                <input id="loc-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="row gap-below">
              <div className="field field-main">
                <label htmlFor="loc-addr">Address</label>
                <input id="loc-addr" placeholder="e.g. 450 Lakeshore Drive" {...form.register('address')} />
              </div>
              <div className="field field-md">
                <label htmlFor="loc-hours">Hours</label>
                <input id="loc-hours" placeholder="e.g. Daily 6am–10pm" {...form.register('hours')} />
              </div>
              <div className="field field-sm">
                <label htmlFor="loc-phone">Phone</label>
                <input id="loc-phone" {...form.register('phone')} />
              </div>
            </div>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="loc-email">Email</label>
                <input id="loc-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('email')} />
              </div>
              <div className="field field-md">
                <label htmlFor="loc-url">Website URL (https://...)</label>
                <input id="loc-url" placeholder="https://example.com" {...form.register('website_url')} />
              </div>
              <div className="field input-sm">
                <label htmlFor="loc-lat">Latitude</label>
                <input id="loc-lat" type="number" step="any" min={-90} max={90} {...form.register('latitude')} />
              </div>
              <div className="field input-sm">
                <label htmlFor="loc-lng">Longitude</label>
                <input id="loc-lng" type="number" step="any" min={-180} max={180} {...form.register('longitude')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="loc-amenities">Amenities (comma-separated)</label>
              <input id="loc-amenities" placeholder="e.g. Playground, Boat Launch, Restrooms, Paved ADA Trail" {...form.register('amenities')} />
            </div>
            <div className="field gap-below">
              <label htmlFor="loc-desc">Description</label>
              <textarea id="loc-desc" rows={2} {...form.register('description')} />
            </div>
            <div className="cluster-section">
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('ada_accessible')} />
                <span>ADA Accessible</span>
              </label>
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_public')} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save Location' : 'Add Location')}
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
        <h2>Locations &amp; Parks ({locations.length})</h2>
        {loadError && locations.length === 0 ? null : locations.length === 0 ? (
          <EmptyState>No locations yet.</EmptyState>
        ) : (
          <div role="region" aria-label="Locations & Parks" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Locations & Parks">
            <thead>
              <tr><th scope="col">Location</th><th scope="col">Category</th><th scope="col">Address &amp; Hours</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
            </thead>
            <tbody>
              {locations.map((loc) => (
                <tr key={loc.id}>
                  <td>
                    <strong>{loc.name}</strong>
                    {loc.ada_accessible && <> <Tag tone="ok">ADA</Tag></>}
                    {loc.amenities && <div className="muted small-text">{loc.amenities}</div>}
                  </td>
                  <td><Tag>{loc.category}</Tag></td>
                  <td>
                    <div>{loc.address || '—'}</div>
                    {loc.hours && <div className="muted small-text">{loc.hours}</div>}
                  </td>
                  <td><Tag tone={loc.is_public ? 'ok' : 'danger'}>{loc.is_public ? 'Public' : 'Hidden'}</Tag></td>
                  <td>
                    <RowActions label={`More actions for location ${loc.name}`}>
                      <button type="button" className="btn sm" aria-label={`Edit location ${loc.name}`} onClick={() => open(loc)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete location ${loc.name}`}
                        onClick={async () => {
                          await api(`/api/directory/locations/${loc.id}`, { method: 'DELETE' });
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
