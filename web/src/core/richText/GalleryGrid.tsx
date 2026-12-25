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
import type { GalleryPhoto } from '../componentTypes.js';

export default function GalleryGrid({ photos, query, onPick }: { photos: GalleryPhoto[]; query: string; onPick: (photo: GalleryPhoto) => void }) {
  return (
  <div className="card-grid gap-below">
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
          className="item panel"
          onClick={() => onPick(p)}
        >
          <img
            src={p.image_url}
            alt={p.alt_text}
            className="cor-gallery-img"
          />
          <div className="small-strong gap-above-sm">{p.title}</div>
          <div className="muted small-text">{p.album_title}</div>
        </button>
      ))}
  </div>
  );
}
