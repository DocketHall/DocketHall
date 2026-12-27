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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { announce } from '../../core/announce.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { ApiError, formatApiError } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import GalleryAlbum from './GalleryAlbum.jsx';
import GalleryAlbumList from './GalleryAlbumList.jsx';
import { publicRequest } from '../../core/publicRequest.js';
import GallerySlideshow from './GallerySlideshow.jsx';
import type { UserPayload } from '../../core/types.js';
import type { Album, AlbumDetail, Photo, PhotoLikes } from './types.js';
import { hasPermission } from '../../core/roles.js';

async function getJson<T>(url: string): Promise<T> {
  const res = await publicRequest(url);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(formatApiError(data, `Request failed (${res.status})`), res.status);
  return data;
}

interface GalleryPublicTabProps {
  me?: UserPayload | null;
  initialAlbumSlug?: string;
  onSlugChange?: (slug: string) => void;
}

export default function GalleryPublicTab({ me = null, initialAlbumSlug = '', onSlugChange }: GalleryPublicTabProps) {
  const [albums, setAlbums] = useState<Album[]>([]);
  const [selectedAlbum, setSelectedAlbum] = useState<AlbumDetail | null>(null);
  const [slideIdx, setSlideIdx] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [albumError, setAlbumError] = useState<{ ref: string; updateUrl: boolean; message: string } | null>(null);
  const [moreBusy, setMoreBusy] = useState(false);
  const [likedIds, setLikedIds] = useState(() => new Set<number>());
  const [shareMsg, setShareMsg] = useState('');
  const { askConfirm, confirmDialog } = useConfirmDialog();

  const loadAlbums = useCallback(async () => {
    setLoading(true);
    setListError('');
    try {
      const data = await getJson<Album[]>('/api/gallery/public/albums');
      setAlbums(Array.isArray(data) ? data : []);
    } catch (err) {
      setAlbums([]);
      // getJson and publicRequest reject with an Error.
      setListError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  const albumSeqRef = useRef(0);
  const openAlbum = useCallback(async (slugOrId: string, updateUrl = true) => {
    const seq = ++albumSeqRef.current;
    setAlbumError(null);
    if (!slugOrId) {
      setSelectedAlbum(null);
      setSlideIdx(null);
      if (updateUrl && onSlugChange) onSlugChange('');
      return;
    }
    try {
      const data = await getJson<AlbumDetail>(`/api/gallery/public/albums/${encodeURIComponent(slugOrId)}`);
      if (seq !== albumSeqRef.current) return;
      setSelectedAlbum(data);
      setSlideIdx(null);
      if (updateUrl && onSlugChange) onSlugChange(data.slug || String(data.id));
    } catch (err) {
      if (seq !== albumSeqRef.current) return;
      setSelectedAlbum(null);
      // Only getJson's ApiError carries a status; a network failure has none.
      const failure = err as ApiError;
      setAlbumError({
        ref: slugOrId,
        updateUrl,
        message: failure.status === 404 ? 'This album is no longer available.' : `This album could not be loaded: ${failure.message}`,
      });
    }
  }, [onSlugChange]);

  const loadMorePhotos = async () => {
    const seq = albumSeqRef.current;
    // The button that calls this is drawn only while an album is open.
    const { id, photos: shown } = selectedAlbum!;
    setMoreBusy(true);
    try {
      const data = await getJson<AlbumDetail>(`/api/gallery/public/albums/${id}?offset=${shown.length}`);
      if (seq !== albumSeqRef.current) return;
      const fresh = (data.photos || []).filter((p) => !shown.some((x) => x.id === p.id));
      // Closing or changing the album moves albumSeqRef on, so it is still open here.
      setSelectedAlbum((alb) => ({ ...alb!, photo_count: fresh.length ? data.photo_count : shown.length, photos: [...alb!.photos, ...fresh] }));
    } catch (err) {
      if (seq === albumSeqRef.current) setAlbumError({ ref: String(id), updateUrl: false, message: `More photos could not be loaded: ${(err as Error).message}` });
    } finally {
      setMoreBusy(false);
    }
  };

  useEffect(() => {
    loadAlbums();
  }, [loadAlbums]);

  useEffect(() => {
    if (initialAlbumSlug) {
      openAlbum(initialAlbumSlug, false);
    } else {
      setSelectedAlbum(null);
      setSlideIdx(null);
    }
  }, [initialAlbumSlug, openAlbum]);

  const photos = useMemo(() => selectedAlbum?.photos || [], [selectedAlbum]);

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

  const handleLike = async (photo: Photo) => {
    if (!photo || likedIds.has(photo.id)) return;
    try {
      const res = await publicRequest(`/api/gallery/public/photos/${photo.id}/like`, { method: 'POST' });
      if (!res.ok) return;
      const updated: PhotoLikes = await res.json();
      setLikedIds((prev) => new Set([...prev, photo.id]));
      setSelectedAlbum((alb) => {
        if (!alb) return alb;
        return {
          ...alb,
          photos: (alb.photos || []).map((p) => (p.id === photo.id ? { ...p, likes_count: updated.likes_count } : p)),
        };
      });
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

      {albumError && (
        <div role="alert" className="error-msg gap-below">
          {albumError.message}{' '}
          <button type="button" className="btn sm" onClick={() => openAlbum(albumError.ref, albumError.updateUrl)}>Try Again</button>
        </div>
      )}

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
          <div role="alert" className="error-msg flush">
            Photo albums could not be loaded: {listError}{' '}
            <button type="button" className="btn sm" onClick={loadAlbums}>Try Again</button>
          </div>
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
