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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { FormEvent, Ref } from 'react';
import type { EditingParcel } from './ProfileHeader.jsx';

export default function ParcelForm({ editingParcel, setEditingParcel, headingRef, parcelError, savingParcel, onSubmit, onCancel }: {
  editingParcel: EditingParcel;
  setEditingParcel: (change: (parcel: EditingParcel) => EditingParcel) => void;
  headingRef?: Ref<HTMLHeadingElement>;
  parcelError: unknown;
  savingParcel: boolean;
  onSubmit: (e: FormEvent) => void;
  onCancel: () => void;
}) {
  return (
    <form className="card" onSubmit={onSubmit}>
      <FormError error={parcelError} fields={{ parcel_id: 'propertyprofilepage-parcel-id', address: 'propertyprofilepage-street-address', owner_name: 'propertyprofilepage-owner-name', zoning_district: 'propertyprofilepage-zoning-district', lot: 'propertyprofilepage-lot', block: 'propertyprofilepage-block', section: 'propertyprofilepage-section', notes: 'propertyprofilepage-notes' }} />
      <div className="between gap-below-sm">
        <h2 ref={headingRef} tabIndex={-1} className="flush">{editingParcel.original ? 'Edit Property / Parcel' : 'Register Property / Parcel'}</h2>
        <button type="button" className="btn sm" onClick={onCancel}>Cancel</button>
      </div>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-parcel-id">Parcel ID (required)</label>
          <input id="propertyprofilepage-parcel-id"
            required
            value={editingParcel.parcel_id}
            onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, parcel_id: value })); }}
            placeholder="e.g. 1903021330001"
          />
        </div>
        <div className="field field-main">
          <label htmlFor="propertyprofilepage-street-address">Street Address</label>
          <input id="propertyprofilepage-street-address"
            value={editingParcel.address}
            onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, address: value })); }}
            placeholder="e.g. 127 WILDWOOD AVE"
          />
        </div>
        <div className="field field-md">
          <label htmlFor="propertyprofilepage-owner-name">Owner Name</label>
          <input id="propertyprofilepage-owner-name"
            value={editingParcel.owner_name}
            onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, owner_name: value })); }}
          />
        </div>
      </div>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-zoning-district">Zoning District</label>
          <input id="propertyprofilepage-zoning-district"
            value={editingParcel.zoning_district}
            onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, zoning_district: value })); }}
            placeholder="e.g. R-1"
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-lot">Lot</label>
          <input id="propertyprofilepage-lot" value={editingParcel.lot} onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, lot: value })); }} />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-block">Block</label>
          <input id="propertyprofilepage-block" value={editingParcel.block} onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, block: value })); }} />
        </div>
        <div className="field field-sm">
          <label htmlFor="propertyprofilepage-section">Section</label>
          <input id="propertyprofilepage-section" value={editingParcel.section} onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, section: value })); }} />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor="propertyprofilepage-notes">Notes</label>
        <input id="propertyprofilepage-notes"
          value={editingParcel.notes}
          onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, notes: value })); }}
          placeholder="Plat, acreage, easements, or property notes"
        />
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn primary sm" busy={savingParcel}>
          {savingParcel ? 'Saving…' : 'Save Property'}
        </BusyButton>
        <button type="button" className="btn sm" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
