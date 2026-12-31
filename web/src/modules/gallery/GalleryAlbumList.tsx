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
import Tag from '../../core/Tag.jsx';
import type { PublicAlbum } from './types.js';
import { counted } from '../../core/words.js';

interface GalleryAlbumListProps {
  albums: PublicAlbum[];
  openAlbum: (slugOrId: string) => void;
}

export default function GalleryAlbumList({ albums, openAlbum }: GalleryAlbumListProps) {
  return (
    <div className="card-grid">
      {albums.map((alb) => (
        <div key={alb.id} className="card stack-md flush">
          {alb.cover_image_url ? (
            <img
              src={alb.cover_image_url}
              alt={`${alb.title} cover`}
              className="svc-photo"
            />
          ) : (
            <div
              className="tone-neutral box-pad small-text svc-photo"
            >
              No Cover Photo
            </div>
          )}
          <div className="between">
            <h2 className="card-title">{alb.title}</h2>
            <Tag>{counted(alb.photo_count, 'photo')}</Tag>
          </div>
          {alb.description && <p className="muted small-text flush">{alb.description}</p>}
          <button
            type="button"
            className="btn sm primary card-actions"
            aria-label={`Open Album: ${alb.title}`}
            onClick={() => openAlbum(alb.slug || String(alb.id))}
          >
            Open Album <span aria-hidden="true">→</span>
          </button>
        </div>
      ))}
    </div>
  );
}
