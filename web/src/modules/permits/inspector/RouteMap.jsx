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

import { formatDateOnly } from '../../../core/api.js';

export default function RouteMap({ parcels, queue, openInspection }) {
  const parcelByAddr = new Map();
  for (const p of parcels) {
    if (p.latitude != null && p.longitude != null && p.address) {
      parcelByAddr.set(p.address.trim().toLowerCase(), p);
    }
  }
  const scheduledStops = queue.filter((ins) => ins.result === 'scheduled');
  const mapped = scheduledStops
    .map((ins) => {
      const match = parcelByAddr.get((ins.property_address || '').trim().toLowerCase());
      return match ? { ins, lat: Number(match.latitude), lng: Number(match.longitude) } : null;
    })
    .filter(Boolean);
  const lats = mapped.map((m) => m.lat);
  const lngs = mapped.map((m) => m.lng);
  const minLat = lats.length ? Math.min(...lats) : 0;
  const maxLat = lats.length ? Math.max(...lats) : 1;
  const minLng = lngs.length ? Math.min(...lngs) : 0;
  const maxLng = lngs.length ? Math.max(...lngs) : 1;
  const spanLat = Math.max(0.002, maxLat - minLat);
  const spanLng = Math.max(0.002, maxLng - minLng);
  const pts = mapped.map((m, i) => ({
    ...m,
    idx: i + 1,
    x: 40 + ((m.lng - minLng) / spanLng) * 520,
    y: 260 - ((m.lat - minLat) / spanLat) * 220,
  }));
  return (
    <div style={{ display: 'grid', gap: '.85rem' }}>
      {pts.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>
          No scheduled inspections currently match parcels with latitude/longitude coordinates. Add coordinates in Property Profiles to plot inspection routes.
        </p>
      ) : (
        <>
        <p id="route-map-summary" className="sr-only">
          Map showing {pts.length} scheduled inspection stop{pts.length === 1 ? '' : 's'}. Use the list below for keyboard selection.
        </p>
        <svg role="group" aria-label="Scheduled inspections route map" aria-describedby="route-map-summary" viewBox="0 0 600 300" style={{ width: '100%', maxHeight: 320, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-500)', borderRadius: 8 }}>
          <title>Scheduled inspections route map ({pts.length} stop{pts.length === 1 ? '' : 's'})</title>
          <line aria-hidden="true" x1="20" y1="150" x2="580" y2="150" stroke="var(--cd-slate-200)" strokeDasharray="4 4" />
          <line aria-hidden="true" x1="300" y1="20" x2="300" y2="280" stroke="var(--cd-slate-200)" strokeDasharray="4 4" />
          {pts.length > 1 && (
            <polyline
              aria-hidden="true"
              fill="none"
              stroke="var(--cd-blue-700)"
              strokeWidth="2"
              strokeDasharray="5 4"
              points={pts.map((pt) => `${pt.x},${pt.y}`).join(' ')}
            />
          )}
          {pts.map((pt) => (
            <g
              key={pt.ins.id}
              role="button"
              tabIndex={0}
              data-focus-key={`stop-${pt.ins.id}`}
              aria-label={`Open stop ${pt.idx}: ${pt.ins.inspection_type} at ${pt.ins.property_address || pt.ins.permit_number}`}
              style={{ cursor: 'pointer' }}
              onClick={() => openInspection(pt.ins)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  openInspection(pt.ins);
                }
              }}
            >
              <circle aria-hidden="true" cx={pt.x} cy={pt.y} r="13" fill="var(--cd-blue-700)" stroke="var(--cd-white)" strokeWidth="2" />
              <text aria-hidden="true" x={pt.x} y={pt.y + 4} textAnchor="middle" fill="var(--cd-white)" fontSize="11" fontWeight="700">
                {pt.idx}
              </text>
            </g>
          ))}
        </svg>
        </>
      )}
      <div style={{ display: 'grid', gap: '.45rem' }}>
        {scheduledStops.map((ins, _i) => {
          const m = pts.find((p) => p.ins.id === ins.id);
          return (
            <div
              key={ins.id}
              className="between"
              onClick={() => openInspection(ins)}
              style={{ padding: '.55rem .75rem', border: '1px solid var(--cd-slate-500)', borderRadius: 6, cursor: 'pointer' }}
            >
              <div>
                <strong>{m ? `#${m.idx} ` : ''}{ins.inspection_type}</strong> — {ins.property_address || ins.permit_number}
                <div className="muted" style={{ fontSize: '.8rem' }}>
                  {formatDateOnly(ins.scheduled_date, 'Unscheduled')}{m ? ` · GPS: ${m.lat.toFixed(5)}, ${m.lng.toFixed(5)}` : ' · No parcel GPS coordinates'}
                </div>
              </div>
              <button
                type="button"
                className="btn sm"
                data-focus-key={`open-${ins.id}`}
                aria-label={`Open ${ins.inspection_type} for ${ins.property_address || ins.permit_number}`}
                onClick={(e) => { e.stopPropagation(); openInspection(ins); }}
              >
                Open
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
