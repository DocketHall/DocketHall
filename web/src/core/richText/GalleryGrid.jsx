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
  <div className="u-display-grid u-cols-repeat-auto-fill-minmax-150px-1fr u-gap-50 u-mb-100">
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
          className="item-card u-text-align-left u-p-40 u-cursor-pointer"
          onClick={() => onPick(p)}
        >
          <img
            src={p.image_url}
            alt={p.alt_text}
            className="u-w-full u-h-90px u-object-fit-cover u-radius-4px"
          />
          <div className="u-fw-600 u-fs-80 u-mt-25">{p.title}</div>
          <div className="muted u-fs-75">{p.album_title}</div>
        </button>
      ))}
  </div>
  );
}
