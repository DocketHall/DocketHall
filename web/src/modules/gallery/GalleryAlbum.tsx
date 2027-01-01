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
import BusyButton from '../../core/BusyButton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import type { Ref } from 'react';
import type { AlbumDetail, PublicPhoto } from './types.js';
import { counted } from '../../core/words.js';

interface GalleryAlbumProps {
  openAlbum: (slugOrId: string) => void;
  albumHeadingRef: Ref<HTMLHeadingElement>;
  selectedAlbum: AlbumDetail;
  photos: PublicPhoto[];
  setSlideIdx: (index: number) => void;
  handleShare: () => void;
  shareMsg: string;
  likedIds: Set<number>;
  handleLike: (photo: PublicPhoto) => void;
  moreBusy: boolean;
  loadMorePhotos: () => void;
}

export default function GalleryAlbum({
  openAlbum,
  albumHeadingRef,
  selectedAlbum,
  photos,
  setSlideIdx,
  handleShare,
  shareMsg,
  likedIds,
  handleLike,
  moreBusy,
  loadMorePhotos,
}: GalleryAlbumProps) {
  return (
    <div className="card">
      <div className="between wraps-head">
        <div className="cluster-center">
          <button type="button" className="btn sm" onClick={() => openAlbum('')}>
            <span aria-hidden="true">←</span> All Albums
          </button>
          <h2 ref={albumHeadingRef} tabIndex={-1} className="card-title">{selectedAlbum.title}</h2>
          <Tag>{counted(Math.max(selectedAlbum.photo_count || 0, photos.length), 'photo')}</Tag>
        </div>
        <div className="actions">
          {photos.length > 0 && (
            <button type="button" className="btn sm primary" onClick={() => setSlideIdx(0)}>
              Start Slideshow
            </button>
          )}
          <button type="button" className="btn sm" onClick={handleShare}>
            {shareMsg || 'Share Album'}
          </button>
        </div>
      </div>
      {selectedAlbum.description && (
        <p className="muted">{selectedAlbum.description}</p>
      )}

      {photos.length === 0 ? (
        <EmptyState>No published photos in this album yet.</EmptyState>
      ) : (
        <div className="card-grid">
          {photos.map((p, idx) => (
            <div key={p.id} className="item-card stack-sm">
              <button
                type="button"
                onClick={() => setSlideIdx(idx)}
                aria-label={`Open slideshow for ${p.title}`}
                className="icon-button"
              >
                <img
                  src={p.image_url}
                  alt={p.alt_text}
                  className="svc-photo"
                />
              </button>
              <strong className="small-text">{p.title}</strong>
              {p.caption && <div className="muted small-text">{p.caption}</div>}
              {p.credit && <div className="muted small-text">Credit: {p.credit}</div>}
              <div className="between card-actions">
                <button type="button" className="btn sm" aria-label={`View photo ${p.title || idx + 1}`} onClick={() => setSlideIdx(idx)}>
                  View
                </button>
                {selectedAlbum.allow_likes && (
                  <BusyButton
                    className="btn sm"
                    unavailable={likedIds.has(p.id)}
                    onClick={() => handleLike(p)}
                    aria-label={`Like ${p.title} (${p.likes_count || 0})`}
                  >
                    <span aria-hidden="true">👍</span> {p.likes_count || 0}
                  </BusyButton>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {photos.length > 0 && (selectedAlbum.photo_count || 0) > photos.length && (
        <BusyButton className="btn sm gap-above-sm" busy={moreBusy} onClick={loadMorePhotos}>
          {moreBusy ? 'Loading…' : `Show More Photos (${photos.length} of ${selectedAlbum.photo_count} shown)`}
        </BusyButton>
      )}
    </div>
  );
}
