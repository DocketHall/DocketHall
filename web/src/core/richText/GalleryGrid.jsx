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

export default function GalleryGrid({ photos, query, onPick }) {
  return (
  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '.5rem', marginBottom: '1rem' }}>
    {photos
      .filter((p) => {
        const q = query.trim().toLowerCase();
        if (!q) return true;
        return (
          (p.title || '').toLowerCase().includes(q)
          || (p.alt_text || '').toLowerCase().includes(q)
          || (p.album_title || '').toLowerCase().includes(q)
        );
      })
      .map((p) => (
        <button
          key={p.id}
          type="button"
          className="item-card"
          style={{ textAlign: 'left', padding: '.4rem', cursor: 'pointer' }}
          onClick={() => onPick(p)}
        >
          <img
            src={p.image_url}
            alt={p.alt_text}
            style={{ width: '100%', height: 90, objectFit: 'cover', borderRadius: 4 }}
          />
          <div style={{ fontWeight: 600, fontSize: '.82rem', marginTop: '.25rem' }}>{p.title}</div>
          <div className="muted" style={{ fontSize: '.74rem' }}>{p.album_title}</div>
        </button>
      ))}
  </div>
  );
}
