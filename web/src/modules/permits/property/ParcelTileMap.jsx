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
import { TILE_SIZE, latToWorldY, lonToWorldX, parcelStatus } from './mapGeometry.js';

export default function ParcelTileMap({ centerLat, centerLon, zoom, onZoomChange, pins, selectedId, onSelectPin }) {
  const width = 720;
  const height = 380;
  const cx = lonToWorldX(centerLon, zoom);
  const cy = latToWorldY(centerLat, zoom);
  const vx0 = cx - width / 2;
  const vy0 = cy - height / 2;
  const maxTile = 2 ** zoom;

  const minTx = Math.floor(vx0 / TILE_SIZE);
  const maxTx = Math.floor((vx0 + width) / TILE_SIZE);
  const minTy = Math.max(0, Math.floor(vy0 / TILE_SIZE));
  const maxTy = Math.min(maxTile - 1, Math.floor((vy0 + height) / TILE_SIZE));

  const tiles = [];
  for (let tx = minTx; tx <= maxTx; tx += 1) {
    const wrappedTx = ((tx % maxTile) + maxTile) % maxTile;
    for (let ty = minTy; ty <= maxTy; ty += 1) {
      tiles.push({
        key: `${zoom}-${tx}-${ty}`,
        left: tx * TILE_SIZE - vx0,
        top: ty * TILE_SIZE - vy0,
        src: `https://tile.openstreetmap.org/${zoom}/${wrappedTx}/${ty}.png`,
      });
    }
  }

  return (
    <div style={{ position: 'relative', width: '100%', height, overflow: 'hidden', borderRadius: 8, border: '1px solid var(--c-slate-300)', background: 'var(--c-slate-200)' }}>
      <div className="u-position-relative u-margin-0-auto" style={{ width, height }}>
        {tiles.map((t) => (
          <img
            key={t.key}
            src={t.src}
            alt=""
            draggable={false}
            className="u-position-absolute u-user-select-none u-pointer-events-none" style={{ left: t.left, top: t.top, width: TILE_SIZE, height: TILE_SIZE }}
          />
        ))}
        {pins.map((p) => {
          const px = lonToWorldX(p.lon, zoom) - vx0;
          const py = latToWorldY(p.lat, zoom) - vy0;
          if (px < -30 || px > width + 30 || py < -30 || py > height + 30) return null;
          const isSel = selectedId === p.id;
          return (
            <button
              key={p.id}
              type="button"
              title={`${p.parcel_id} — ${p.address} (${parcelStatus(p).label})`}
              aria-pressed={isSel}
              onClick={() => onSelectPin(p)}
              style={{
                position: 'absolute',
                left: px,
                top: py,
                transform: 'translate(-50%, -50%)',
                width: isSel ? 28 : 24,
                height: isSel ? 28 : 24,
                borderRadius: '50%',
                background: p.color,
                border: isSel ? '3px solid var(--c-slate-900)' : '2px solid var(--c-white)',
                boxShadow: '0 2px 6px rgba(15,23,42,.38)',
                cursor: 'pointer',
                padding: 0,
                zIndex: isSel ? 10 : 5,
                color: 'var(--c-white)',
                fontSize: '.8rem',
                fontWeight: 700,
                lineHeight: 1,
              }}
              aria-label={`Select parcel ${p.parcel_id} ${p.address} (${parcelStatus(p).label})`}
            >
              <span aria-hidden="true">{parcelStatus(p).glyph}</span>
            </button>
          );
        })}
      </div>
      <div className="u-position-absolute u-top-10px u-right-10px u-display-grid u-gap-4px u-z-index-20">
        <button type="button" className="btn sm u-background-white u-min-width-28px u-padding-2px-8px" onClick={() => onZoomChange(Math.min(18, zoom + 1))} aria-label="Zoom in">+</button>
        <button type="button" className="btn sm u-background-white u-min-width-28px u-padding-2px-8px" onClick={() => onZoomChange(Math.max(11, zoom - 1))} aria-label="Zoom out">&minus;</button>
      </div>
      <div className="u-position-absolute u-bottom-4px u-right-8px u-background-rgba-255-255-255-0p85 u-padding-1px-6px u-border-radius-4px u-font-size-0p7rem u-color-slate-700 u-z-index-20">
        &copy; OpenStreetMap contributors
      </div>
    </div>
  );
}
