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
import type { MapParcel } from '../detailTypes.js';
import { counted } from '../../../core/words.js';

/** What is open on a parcel. Code cases that could not be counted are not shown as none. */
function OpenCounts({ parcel }: { parcel: MapParcel }) {
  const permits = parcel.active_permits;
  const cases = parcel.open_code_cases;
  const parts = [permits > 0 ? counted(permits, 'active permit') : '', (cases ?? 0) > 0 ? counted(cases ?? 0, 'open code case') : ''].filter(Boolean);
  return (
    <>
      {cases === null && <div className="muted small-text">Code cases unavailable</div>}
      {parts.length > 0 && <div className="muted small-text">{parts.join(' · ')}</div>}
    </>
  );
}

export default function MapParcelList({ mapParcels, selectedMp, onSelect }: {
  mapParcels: MapParcel[]; selectedMp: MapParcel | null; onSelect: (parcel: MapParcel) => void;
}) {
  return (
    <div className="surface box-pad-sm scroll-y list-grid">
      <div className="kicker">
        Registered Parcels ({mapParcels.length})
      </div>
      {!mapParcels.length ? (
        <div className="muted small-text">
          No registered parcels yet. Add a parcel below or search any address above.
        </div>
      ) : mapParcels.map((mp) => {
        const isSel = selectedMp && selectedMp.id === mp.id;
        const dotColor = (mp.open_code_cases ?? 0) > 0 ? 'var(--cd-red-600)' : mp.open_code_cases === null ? 'var(--cd-slate-600)' : (mp.active_permits > 0 ? 'var(--cd-blue-600)' : 'var(--cd-green-700)');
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
            <div className="icon-row small-strong">
              <span aria-hidden="true" style={{ width: 16, height: 16, borderRadius: '50%', background: dotColor, color: 'var(--cd-white)', fontSize: '.7rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>{parcelStatus(mp).glyph}</span>
              <span className="sr-only">{parcelStatus(mp).label}: </span>
              <span>{mp.address || mp.parcel_id}</span>
            </div>
            <div className="muted small-text">
              {mp.parcel_id}
              {mp.zoning_district ? ` · ${mp.zoning_district}` : ''}
              {mp.owner_name ? ` · ${mp.owner_name}` : ''}
            </div>
            <OpenCounts parcel={mp} />
          </button>
        );
      })}
    </div>
  );
}
