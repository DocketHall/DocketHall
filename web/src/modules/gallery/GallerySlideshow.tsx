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
import BusyButton from '../../core/BusyButton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import type { AlbumDetail, PublicPhoto } from './types.js';

interface GallerySlideshowProps {
  activePhoto: PublicPhoto;
  setSlideIdx: (index: number | null) => void;
  slideSpoken: string;
  slideIdx: number;
  photos: PublicPhoto[];
  selectedAlbum: AlbumDetail | null;
  likedIds: Set<number>;
  handleLike: (photo: PublicPhoto) => void;
  handleShare: () => void;
  shareMsg: string;
}

export default function GallerySlideshow({
  activePhoto,
  setSlideIdx,
  slideSpoken,
  slideIdx,
  photos,
  selectedAlbum,
  likedIds,
  handleLike,
  handleShare,
  shareMsg,
}: GallerySlideshowProps) {
  return (
    <>
        <ModalDialog
          className="modal-backdrop"
          ariaLabel={`Slideshow: ${activePhoto.title}`}
          onClose={() => setSlideIdx(null)}
        >
          <div className="modal-card lg">
            {/* Inside the dialog, and mounted before the first change. */}
            <div className="sr-only" role="status" data-testid="slide-status">{slideSpoken}</div>
            <div className="between gap-below-sm">
              <strong>
                {activePhoto.title} ({slideIdx + 1} / {photos.length})
              </strong>
              <CloseDialogButton className="btn sm">Close (Esc)</CloseDialogButton>
            </div>
            <div className="gap-below-sm">
              <img
                src={activePhoto.image_url}
                alt={activePhoto.alt_text}
                className="svc-stage-image"
              />
            </div>
            {activePhoto.caption && <p className="gap-below-sm flush-top">{activePhoto.caption}</p>}
            {activePhoto.credit && <p className="muted small-text gap-below-sm flush-top">Photo Credit: {activePhoto.credit}</p>}
            <div className="between wraps">
              <div className="actions">
                <button
                  type="button"
                  className="btn sm"
                  disabled={photos.length <= 1}
                  onClick={() => setSlideIdx((slideIdx - 1 + photos.length) % photos.length)}
                >
                  <span aria-hidden="true">←</span> Previous
                </button>
                <button
                  type="button"
                  className="btn sm"
                  disabled={photos.length <= 1}
                  onClick={() => setSlideIdx((slideIdx + 1) % photos.length)}
                >
                  Next <span aria-hidden="true">→</span>
                </button>
              </div>
              <div className="actions">
                {selectedAlbum?.allow_likes && (
                  <BusyButton
                    className="btn sm"
                    unavailable={likedIds.has(activePhoto.id)}
                    onClick={() => handleLike(activePhoto)}
                  >
                    <span aria-hidden="true">👍</span> Like ({activePhoto.likes_count || 0})
                  </BusyButton>
                )}
                <button type="button" className="btn sm" onClick={handleShare}>
                  {shareMsg || 'Share'}
                </button>
              </div>
            </div>
          </div>
        </ModalDialog>
    </>
  );
}
