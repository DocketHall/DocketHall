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

const EDIT_FIELDS = ['parcel_id', 'address', 'owner_name', 'lot', 'block', 'section', 'zoning_district', 'building_name', 'suite_name', 'notes'];

/** What the edit form starts with for the open parcel. */
function editValues(parcel) {
  const values = Object.fromEntries(EDIT_FIELDS.map((key) => [key, parcel[key] || '']));
  return { ...values, original: parcel.id ? parcel : null };
}

export default function ProfileHeader({ profile, headingRef, onEdit }) {
  return (
    <div className="card" style={{ overflow: 'visible' }}>
      <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 ref={headingRef} tabIndex={-1} style={{ margin: 0 }}>{profile.parcel.address || `Parcel ${profile.parcel.parcel_id}`}</h2>
          <div className="muted" style={{ fontSize: '.88rem', marginTop: 4 }}>
            Parcel ID: <strong>{profile.parcel.parcel_id || '—'}</strong>
            {profile.parcel.owner_name && <> · Owner: <strong>{profile.parcel.owner_name}</strong></>}
            {profile.parcel.zoning_district && <> · Zoning: <strong>{profile.parcel.zoning_district}</strong></>}
            {(profile.parcel.lot || profile.parcel.block) && (
              <> · Lot {profile.parcel.lot || '—'} / Block {profile.parcel.block || '—'}</>
            )}
          </div>
        </div>
        <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <button
            type="button"
            className="btn sm"
            onClick={() => onEdit(editValues(profile.parcel))}
          >
            Edit Property
          </button>
          <span className="badge neutral">Permits: {profile.permits.length}</span>
          <span className="badge neutral">Inspections: {profile.inspections.length}</span>
          <span className="badge neutral">Compliance: {profile.compliance_programs.length}</span>
          <span className={`badge ${profile.code_enforcement.length > 0 ? 'disabled' : 'active'}`}>
            Code Cases: {profile.code_enforcement.length}
          </span>
        </div>
      </div>
    </div>
  );
}
