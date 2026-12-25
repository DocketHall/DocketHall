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
import type { Ref } from 'react';
import type { PropertyProfile } from '../detailTypes.js';

const EDIT_FIELDS = ['parcel_id', 'address', 'owner_name', 'lot', 'block', 'section', 'zoning_district', 'building_name', 'suite_name', 'notes'] as const;

/** The edit form's values, with the registered parcel they were taken from. */
export type EditingParcel = Record<(typeof EDIT_FIELDS)[number], string> & { original?: PropertyProfile['parcel'] | null };

/** What the edit form starts with for the open parcel. */
function editValues(parcel: PropertyProfile['parcel']): EditingParcel {
  // fromEntries forgets the names; every one of EDIT_FIELDS is there.
  const values = Object.fromEntries(EDIT_FIELDS.map((key) => [key, parcel[key] || ''])) as Record<(typeof EDIT_FIELDS)[number], string>;
  return { ...values, original: parcel.id ? parcel : null };
}

export default function ProfileHeader({ profile, headingRef, onEdit }: {
  profile: PropertyProfile; headingRef?: Ref<HTMLHeadingElement>; onEdit: (values: EditingParcel) => void;
}) {
  return (
    <div className="card">
      <div className="between wraps">
        <div>
          <h2 ref={headingRef} tabIndex={-1} className="flush">{profile.parcel.address || `Parcel ${profile.parcel.parcel_id}`}</h2>
          <div className="muted gap-above-sm">
            Parcel ID: <strong>{profile.parcel.parcel_id || '—'}</strong>
            {profile.parcel.owner_name && <> · Owner: <strong>{profile.parcel.owner_name}</strong></>}
            {profile.parcel.zoning_district && <> · Zoning: <strong>{profile.parcel.zoning_district}</strong></>}
            {(profile.parcel.lot || profile.parcel.block) && (
              <> · Lot {profile.parcel.lot || '—'} / Block {profile.parcel.block || '—'}</>
            )}
          </div>
        </div>
        <div className="cluster-center">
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
