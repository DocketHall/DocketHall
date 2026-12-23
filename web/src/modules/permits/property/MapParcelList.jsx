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
import { parcelStatus } from './mapGeometry.js';

export default function MapParcelList({ mapParcels, selectedMp, onSelect }) {
  return (
    <div className="u-border-1px-solid-slate-200 u-border-radius-8px u-max-height-380px u-overflow-y-auto u-padding-0p4rem u-display-grid u-gap-0p35rem u-background-slate-50">
      <div className="u-font-size-0p78rem u-font-weight-700 u-color-slate-600 u-padding-0p15rem-0p35rem">
        Registered Parcels ({mapParcels.length})
      </div>
      {!mapParcels.length ? (
        <div className="muted u-font-size-0p84rem u-padding-0p35rem">
          No registered parcels yet. Add a parcel below or search any address above.
        </div>
      ) : mapParcels.map((mp) => {
        const isSel = selectedMp && selectedMp.id === mp.id;
        const dotColor = mp.open_code_cases > 0 ? 'var(--c-red-600)' : (mp.active_permits > 0 ? 'var(--c-blue-600)' : 'var(--c-green-700)');
        return (
          <button
            key={mp.id}
            type="button"
            aria-pressed={Boolean(isSel)}
            onClick={() => onSelect(mp)}
            style={{
              textAlign: 'left',
              padding: '.45rem .55rem',
              borderRadius: 6,
              border: isSel ? '1px solid var(--c-blue-600)' : '1px solid var(--c-slate-200)',
              background: isSel ? 'var(--c-blue-50)' : 'var(--c-white)',
              cursor: 'pointer',
              display: 'grid',
              gap: '.15rem',
            }}
          >
            <div className="u-display-flex u-align-items-center u-gap-0p4rem u-font-weight-600 u-font-size-0p86rem u-color-slate-900">
              <span aria-hidden="true" className="u-width-16px u-height-16px u-border-radius-50pct u-color-white u-font-size-0p7rem u-font-weight-700 u-display-inline-flex u-align-items-center u-justify-content-center u-flex-shrink-0" style={{ background: dotColor }}>{parcelStatus(mp).glyph}</span>
              <span className="sr-only">{parcelStatus(mp).label}: </span>
              <span>{mp.address || mp.parcel_id}</span>
            </div>
            <div className="muted u-font-size-0p76rem">
              {mp.parcel_id}
              {mp.zoning_district ? ` · ${mp.zoning_district}` : ''}
              {mp.owner_name ? ` · ${mp.owner_name}` : ''}
            </div>
            {(mp.active_permits > 0 || mp.open_code_cases > 0) && (
              <div className="u-font-size-0p74rem u-color-slate-700">
                {mp.active_permits > 0 ? `${mp.active_permits} active permit(s)` : ''}
                {mp.active_permits > 0 && mp.open_code_cases > 0 ? ' · ' : ''}
                {mp.open_code_cases > 0 ? `${mp.open_code_cases} open code case(s)` : ''}
              </div>
            )}
          </button>
        );
      })}
    </div>
  );
}
