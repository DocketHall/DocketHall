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

import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import type { ParcelOut } from '../../core/apiTypes/index.js';

/** Every field holds text. */
const BLANK = { parcel_id: '', address: '', building_name: '', suite_name: '', owner_name: '', zoning_district: '', latitude: '', longitude: '' };

const FIELD_IDS = {
  parcel_id: 'permitsreviewpage-parcel-id',
  address: 'permitsreviewpage-address',
  owner_name: 'permitsreviewpage-owner-name',
  building_name: 'permitsreviewpage-building',
  suite_name: 'permitsreviewpage-suite-unit',
  zoning_district: 'permitsreviewpage-zoning',
  latitude: 'permitsreviewpage-lat',
  longitude: 'permitsreviewpage-lon',
};

export default function NewParcelForm() {
  const showToast = useToast();
  const form = useAppForm({
    values: BLANK,
    blankAfter: true,
    send: (values) => {
      // An empty latitude is not a number.
      const body: Record<string, unknown> = Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim() !== ''));
      for (const k of ['latitude', 'longitude']) if (k in body) body[k] = Number(body[k]);
      return api<ParcelOut>('/api/permits/parcels', { method: 'POST', body: JSON.stringify(body) });
    },
    done: () => {
      showToast('Parcel added', 'ok');
      return refresh('/api/permits/parcels');
    },
  });
  return (
    <Form of={form} fields={FIELD_IDS} className="row row-end">
      <Field label="Parcel ID" className="field-sm" required>
        <input id="permitsreviewpage-parcel-id" placeholder="e.g. 12-030-21" {...form.register('parcel_id')} />
      </Field>
      <div className="field field-main">
        <label htmlFor="permitsreviewpage-address">Address</label>
        <input id="permitsreviewpage-address" placeholder="101 Main St" {...form.register('address')} />
      </div>
      <div className="field field-sm">
        <label htmlFor="permitsreviewpage-owner-name">Owner Name</label>
        <input id="permitsreviewpage-owner-name" {...form.register('owner_name')} />
      </div>
      <div className="field field-sm">
        <label htmlFor="permitsreviewpage-building">Building</label>
        <input id="permitsreviewpage-building" {...form.register('building_name')} />
      </div>
      <div className="field field-sm">
        <label htmlFor="permitsreviewpage-suite-unit">Suite/Unit</label>
        <input id="permitsreviewpage-suite-unit" {...form.register('suite_name')} />
      </div>
      <div className="field field-sm">
        <label htmlFor="permitsreviewpage-zoning">Zoning</label>
        <input id="permitsreviewpage-zoning" placeholder="e.g. R-1" {...form.register('zoning_district')} />
      </div>
      <div className="field field-short">
        <label htmlFor="permitsreviewpage-lat">Lat</label>
        <input id="permitsreviewpage-lat" type="number" step="any" placeholder="45.0" {...form.register('latitude')} />
      </div>
      <div className="field field-short">
        <label htmlFor="permitsreviewpage-lon">Lon</label>
        <input id="permitsreviewpage-lon" type="number" step="any" placeholder="-92.9" {...form.register('longitude')} />
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Add Parcel</BusyButton>
    </Form>
  );
}
