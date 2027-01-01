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

import React, { useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import LoadError from '../../core/LoadError.jsx';
import { announce } from '../../core/announce.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { listOf } from '../../core/loaded.js';
import { usePublicApi } from '../../core/usePublicApi.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import GalleryAlbum from './GalleryAlbum.jsx';
import GalleryAlbumList from './GalleryAlbumList.jsx';
import GallerySlideshow from './GallerySlideshow.jsx';
import type { UserPayload } from '../../core/types.js';
import type { PublicPhoto } from './types.js';
import { useOpenAlbum } from './useOpenAlbum.js';
import { hasPermission } from '../../core/roles.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import type { PhotoLikesOut, PublicAlbumOut } from '../../core/apiTypes/index.js';

interface GalleryPublicTabProps {
  me?: UserPayload | null;
  initialAlbumSlug?: string;
  onSlugChange?: (slug: string) => void;
}

export default function GalleryPublicTab({ me = null, initialAlbumSlug = '', onSlugChange }: GalleryPublicTabProps) {
  const { data, loading, error: listError, reload } = usePublicApi<PublicAlbumOut[]>('/api/gallery/public/albums');
  const albums = listOf(data);
  const { album: selectedAlbum, photos, missing, problem, openAlbum, moreBusy, loadMorePhotos, setLikes } = useOpenAlbum(initialAlbumSlug, onSlugChange);
  const [slideIdx, setSlideIdx] = useState<number | null>(null);
  const [likedIds, setLikedIds] = useState(() => new Set<number>());
  const [shareMsg, setShareMsg] = useState('');
  const { askConfirm, confirmDialog } = useConfirmDialog();

  useEffect(() => { setSlideIdx(null); }, [initialAlbumSlug, selectedAlbum?.id]);

  useEffect(() => {
    if (slideIdx === null) return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSlideIdx(null);
      if (e.key === 'ArrowRight') setSlideIdx((i) => (i === null ? null : (i + 1) % Math.max(1, photos.length)));
      if (e.key === 'ArrowLeft') setSlideIdx((i) => (i === null ? null : (i - 1 + photos.length) % Math.max(1, photos.length)));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [slideIdx, photos.length]);

  const handleLike = async (photo: PublicPhoto) => {
    if (!photo || likedIds.has(photo.id)) return;
    try {
      const updated = await publicFetch<PhotoLikesOut>(`/api/gallery/public/photos/${photo.id}/like`, { method: 'POST' });
      setLikedIds((prev) => new Set([...prev, photo.id]));
      setLikes(photo.id, updated.likes_count);
    } catch {
      // ignore
    }
  };

  const handleShare = async () => {
    const url = window.location.href;
    try {
      await navigator.clipboard.writeText(url);
      setShareMsg('Link copied!');
      announce('Link copied');
      setTimeout(() => setShareMsg(''), 2500);
    } catch {
      await askConfirm({
        title: 'Share Gallery Link',
        message: 'Clipboard access is unavailable. Copy the link below:',
        promptLabel: 'Gallery URL',
        promptDefault: url,
        confirmLabel: 'Done',
        cancelLabel: 'Close',
      });
    }
  };

  // Opening the slideshow is announced by the dialog; only later photos need saying.
  const [slideSpoken, setSlideSpoken] = useState('');
  const shownSlideRef = useRef<number | null>(null);
  useEffect(() => {
    const before = shownSlideRef.current;
    shownSlideRef.current = slideIdx;
    const photo = slideIdx === null ? null : photos[slideIdx];
    setSlideSpoken(photo && before !== null && before !== slideIdx
      // There is only a photo while slideIdx is a number.
      ? `Photo ${slideIdx! + 1} of ${photos.length}: ${photo.title}. ${photo.alt_text || ''}`.trim()
      : '');
  }, [slideIdx, photos]);

  const activePhoto = slideIdx !== null && photos[slideIdx] ? photos[slideIdx] : null;
  const albumHeadingRef = useViewFocus(selectedAlbum?.id, { ready: Boolean(selectedAlbum) || !loading });
  usePageTitle(selectedAlbum?.title);

  return (
    <div id="tab-gallery">
      <div className="between gap-below">
        <p className="muted flush">
          Explore municipal event albums, parks, facilities, and community highlights.
        </p>
        {hasPermission(me, 'gallery.manage') && (
          <a href="/app/gallery-manage" className="btn sm">Manage Photo Gallery <span aria-hidden="true">→</span></a>
        )}
      </div>

      {missing && <NotFoundNote what="album" />}
      {problem && <LoadError message={problem.message} onRetry={problem.retry} />}

      {selectedAlbum ? (
        <GalleryAlbum
          openAlbum={openAlbum}
          albumHeadingRef={albumHeadingRef}
          selectedAlbum={selectedAlbum}
          photos={photos}
          setSlideIdx={setSlideIdx}
          handleShare={handleShare}
          shareMsg={shareMsg}
          likedIds={likedIds}
          handleLike={handleLike}
          moreBusy={moreBusy}
          loadMorePhotos={loadMorePhotos}
        />
      ) : listError ? (
        <div className="card">
          <LoadError what="Photo albums" message={listError} onRetry={reload} />
        </div>
      ) : loading ? (
        <div className="card"><LoadingSkeleton variant="table" label="Loading photo albums…" /></div>
      ) : albums.length === 0 ? (
        <div className="card"><EmptyState>No public photo albums available yet.</EmptyState></div>
      ) : (
        <GalleryAlbumList albums={albums} openAlbum={openAlbum} />
      )}

      {activePhoto && (
        <GallerySlideshow
          activePhoto={activePhoto}
          setSlideIdx={setSlideIdx}
          slideSpoken={slideSpoken}
          // activePhoto is only set while slideIdx is.
          slideIdx={slideIdx!}
          photos={photos}
          selectedAlbum={selectedAlbum}
          likedIds={likedIds}
          handleLike={handleLike}
          handleShare={handleShare}
          shareMsg={shareMsg}
        />
      )}
      {confirmDialog}
    </div>
  );
}
