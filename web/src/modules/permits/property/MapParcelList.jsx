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
    <div style={{ border: '1px solid var(--cd-border-interactive)', borderRadius: 8, maxHeight: 380, overflowY: 'auto', padding: '.4rem', display: 'grid', gap: '.35rem', background: 'var(--cd-slate-50)' }}>
      <div style={{ fontSize: '.78rem', fontWeight: 700, color: 'var(--cd-slate-600)', padding: '.15rem .35rem' }}>
        Registered Parcels ({mapParcels.length})
      </div>
      {!mapParcels.length ? (
        <div className="muted" style={{ fontSize: '.84rem', padding: '.35rem' }}>
          No registered parcels yet. Add a parcel below or search any address above.
        </div>
      ) : mapParcels.map((mp) => {
        const isSel = selectedMp && selectedMp.id === mp.id;
        const dotColor = mp.open_code_cases > 0 ? 'var(--cd-red-600)' : (mp.active_permits > 0 ? 'var(--cd-blue-600)' : 'var(--cd-green-700)');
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
              border: isSel ? '1px solid var(--cd-blue-600)' : '1px solid var(--cd-border-interactive)',
              background: isSel ? 'var(--cd-blue-50)' : 'var(--cd-white)',
              cursor: 'pointer',
              display: 'grid',
              gap: '.15rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem', fontWeight: 600, fontSize: '.86rem', color: 'var(--cd-slate-900)' }}>
              <span aria-hidden="true" style={{ width: 16, height: 16, borderRadius: '50%', background: dotColor, color: 'var(--cd-white)', fontSize: '.7rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>{parcelStatus(mp).glyph}</span>
              <span className="sr-only">{parcelStatus(mp).label}: </span>
              <span>{mp.address || mp.parcel_id}</span>
            </div>
            <div className="muted" style={{ fontSize: '.76rem' }}>
              {mp.parcel_id}
              {mp.zoning_district ? ` · ${mp.zoning_district}` : ''}
              {mp.owner_name ? ` · ${mp.owner_name}` : ''}
            </div>
            {(mp.active_permits > 0 || mp.open_code_cases > 0) && (
              <div style={{ fontSize: '.74rem', color: 'var(--cd-slate-700)' }}>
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
