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

import type { Ref } from 'react';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { changedRecordFields } from '../../../core/recordForm.js';
import { useToast } from '../../../core/toast.jsx';
import type { EditingParcel } from './ProfileHeader.jsx';
import type { ParcelOut } from '../../../core/apiTypes/index.js';

const FIELD_IDS = {
  parcel_id: 'propertyprofilepage-parcel-id',
  address: 'propertyprofilepage-street-address',
  owner_name: 'propertyprofilepage-owner-name',
  zoning_district: 'propertyprofilepage-zoning-district',
  lot: 'propertyprofilepage-lot',
  block: 'propertyprofilepage-block',
  section: 'propertyprofilepage-section',
  notes: 'propertyprofilepage-notes',
};

export default function ParcelForm({ editing, headingRef, onSaved, onCancel }: {
  editing: EditingParcel; headingRef?: Ref<HTMLHeadingElement>; onSaved: (saved: ParcelOut) => void; onCancel: () => void;
}) {
  const showToast = useToast();
  const { original, ...opened } = editing;
  // Another ID adds another parcel; it does not rename this one. The server refuses an ID that exists.
  const sameParcel = (parcelId: string) => (original && parcelId.trim() === original.parcel_id ? original : null);
  const form = useAppForm({
    values: opened,
    send: (values) => {
      const changed = sameParcel(values.parcel_id);
      return changed
        ? api<ParcelOut>(`/api/permits/parcels/${changed.id}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(values, changed)), opened: changed })
        : api<ParcelOut>('/api/permits/parcels', { method: 'POST', body: JSON.stringify({ ...values, parcel_id: values.parcel_id.trim() }) });
    },
    done: (saved, values) => {
      showToast(`Saved parcel ${saved.parcel_id}${original && !sameParcel(values.parcel_id) ? `. Parcel ${original.parcel_id} is unchanged.` : ''}`, 'ok');
      onSaved(saved);
    },
  });
  return (
    <Form of={form} fields={FIELD_IDS} className="card">
      <div className="between gap-below-sm">
        <h2 ref={headingRef} tabIndex={-1} className="flush">{original ? 'Edit Property / Parcel' : 'Register Property / Parcel'}</h2>
        <button type="button" className="btn sm" onClick={onCancel}>Cancel</button>
      </div>
      <div className="row gap-below">
        <Field label="Parcel ID" className="field-sm" required>
          <input id="propertyprofilepage-parcel-id" placeholder="e.g. 1903021330001" {...form.register('parcel_id')} />
        </Field>
        <div className="field field-main">
          <label htmlFor="propertyprofilepage-street-address">Street Address</label>
          <input id="propertyprofilepage-street-address" placeholder="e.g. 127 WILDWOOD AVE" {...form.register('address')} />
        </div>
        <div className="field field-md">
          <label htmlFor="propertyprofilepage-owner-name">Owner Name</label>
          <input id="propertyprofilepage-owner-name" {...form.register('owner_name')} />
        </div>
      </div>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-zoning-district">Zoning District</label>
          <input id="propertyprofilepage-zoning-district" placeholder="e.g. R-1" {...form.register('zoning_district')} />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-lot">Lot</label>
          <input id="propertyprofilepage-lot" {...form.register('lot')} />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-block">Block</label>
          <input id="propertyprofilepage-block" {...form.register('block')} />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-section">Section</label>
          <input id="propertyprofilepage-section" {...form.register('section')} />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor="propertyprofilepage-notes">Notes</label>
        <input id="propertyprofilepage-notes" placeholder="Plat, acreage, easements, or property notes" {...form.register('notes')} />
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn primary sm" busy={form.busy}>
          {form.busy ? 'Saving…' : 'Save Property'}
        </BusyButton>
        <button type="button" className="btn sm" onClick={onCancel}>Cancel</button>
      </div>
    </Form>
  );
}
