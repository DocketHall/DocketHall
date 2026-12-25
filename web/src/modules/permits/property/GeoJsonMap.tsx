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
import type { GeoFeature, Projection } from './mapData.js';

export default function GeoJsonMap({ geojsonFeatures, mapParcels, proj, openParcel }: {
  geojsonFeatures: GeoFeature[]; mapParcels: MapParcel[]; proj: Projection;
  openParcel: (parcelId: string, address: string) => void;
}) {
  return (
    <>
    <p id="parcel-map-summary" className="sr-only">
      GeoJSON parcel map displaying {geojsonFeatures.length} parcel feature{geojsonFeatures.length === 1 ? '' : 's'}.
    </p>
    <svg role="group" aria-label="GeoJSON parcel map" aria-describedby="parcel-map-summary" viewBox="0 0 600 300" className="surface prm-map-svg">
      <title>GeoJSON parcel map ({geojsonFeatures.length} parcel{geojsonFeatures.length === 1 ? '' : 's'})</title>
      {geojsonFeatures.map((f, idx) => {
        const rings = f.geometry?.type === 'Polygon' ? f.geometry.coordinates : (f.geometry?.type === 'MultiPolygon' ? f.geometry.coordinates.flat() : []);
        const props = f.properties || {};
        const fPid = props.parcel_id || props.PARCEL_ID || props.PIN || '';
        const fAddr = props.address || props.ADDRESS || props.SITE_ADDR || '';
        const selectFeature = () => {
          if (fPid || fAddr) {
            openParcel(String(fPid), String(fAddr));
          }
        };
        return rings.map((ring, rIdx) => {
          const pts = ring.map((c) => proj(Number(c[0]), Number(c[1])).join(',')).join(' ');
          return (
            <polygon
              key={`${idx}-${rIdx}`}
              role="button"
              tabIndex={0}
              aria-label={`Select parcel ${fPid || fAddr || `#${idx + 1}`}`}
              points={pts}
              fill="var(--cd-blue-100)"
              stroke="var(--cd-blue-700)"
              strokeWidth="1.2"
              className="clickable"
              onClick={selectFeature}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  selectFeature();
                }
              }}
            >
              <title>{fPid || fAddr || `Parcel #${idx + 1}`}</title>
            </polygon>
          );
        });
      })}
      {mapParcels.map((mp, idx) => {
        const [cx, cy] = (mp.longitude != null && mp.latitude != null)
          ? proj(Number(mp.longitude), Number(mp.latitude))
          : [55 + (idx % 8) * 68, 48 + Math.floor(idx / 8) * 58];
        const fill = (mp.open_code_cases ?? 0) > 0 ? 'var(--cd-red-600)' : mp.open_code_cases === null ? 'var(--cd-slate-600)' : (mp.active_permits > 0 ? 'var(--cd-blue-700)' : 'var(--cd-green-700)');
        const selectParcel = () => openParcel(mp.parcel_id || '', mp.address || '');
        return (
          <g
            key={mp.id}
            role="button"
            tabIndex={0}
            aria-label={`Open parcel ${mp.parcel_id || ''} ${mp.address || ''} (${parcelStatus(mp).label})`}
            className="clickable"
            onClick={selectParcel}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                selectParcel();
              }
            }}
          >
            <circle aria-hidden="true" cx={cx} cy={cy} r="9" fill={fill} stroke="var(--cd-white)" strokeWidth="2" />
            <text aria-hidden="true" x={cx} y={cy + 4} textAnchor="middle" fontSize="11" fontWeight="700" fill="var(--cd-white)">
              {parcelStatus(mp).glyph}
            </text>
            <text aria-hidden="true" x={cx} y={cy + 20} textAnchor="middle" fontSize="9" fill="var(--cd-slate-700)">
              {mp.parcel_id}
            </text>
            <title>{`${mp.parcel_id} — ${mp.address} (Permits: ${mp.active_permits}, Code: ${mp.open_code_cases ?? 'unavailable'})`}</title>
          </g>
        );
      })}
    </svg>
    </>
  );
}
