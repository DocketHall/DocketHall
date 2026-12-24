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
import BusyButton from '../../core/BusyButton.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { ApiError, formatApiError } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { publicRequest } from '../../core/publicRequest.js';

async function getJson(url) {
  const res = await publicRequest(url);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(formatApiError(data, `Request failed (${res.status})`), res.status);
  return data;
}

export default function GalleryPublicTab({ me = null, initialAlbumSlug = '', onSlugChange }) {
  const [albums, setAlbums] = useState([]);
  const [selectedAlbum, setSelectedAlbum] = useState(null);
  const [slideIdx, setSlideIdx] = useState(null);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [albumError, setAlbumError] = useState(null);
  const [moreBusy, setMoreBusy] = useState(false);
  const [likedIds, setLikedIds] = useState(() => new Set());
  const [shareMsg, setShareMsg] = useState('');
  const { askConfirm, confirmDialog } = useConfirmDialog();

  const loadAlbums = useCallback(async () => {
    setLoading(true);
    setListError('');
    try {
      const data = await getJson('/api/gallery/public/albums');
      setAlbums(Array.isArray(data) ? data : []);
    } catch (err) {
      setAlbums([]);
      setListError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  const albumSeqRef = useRef(0);
  const openAlbum = useCallback(async (slugOrId, updateUrl = true) => {
    const seq = ++albumSeqRef.current;
    setAlbumError(null);
    if (!slugOrId) {
      setSelectedAlbum(null);
      setSlideIdx(null);
      if (updateUrl && onSlugChange) onSlugChange('');
      return;
    }
    try {
      const data = await getJson(`/api/gallery/public/albums/${encodeURIComponent(slugOrId)}`);
      if (seq !== albumSeqRef.current) return;
      setSelectedAlbum(data);
      setSlideIdx(null);
      if (updateUrl && onSlugChange) onSlugChange(data.slug || String(data.id));
    } catch (err) {
      if (seq !== albumSeqRef.current) return;
      setSelectedAlbum(null);
      setAlbumError({
        ref: slugOrId,
        updateUrl,
        message: err.status === 404 ? 'This album is no longer available.' : `This album could not be loaded: ${err.message}`,
      });
    }
  }, [onSlugChange]);

  const loadMorePhotos = async () => {
    const seq = albumSeqRef.current;
    const { id, photos: shown } = selectedAlbum;
    setMoreBusy(true);
    try {
      const data = await getJson(`/api/gallery/public/albums/${id}?offset=${shown.length}`);
      if (seq !== albumSeqRef.current) return;
      const fresh = (data.photos || []).filter((p) => !shown.some((x) => x.id === p.id));
      setSelectedAlbum((alb) => ({ ...alb, photo_count: fresh.length ? data.photo_count : shown.length, photos: [...alb.photos, ...fresh] }));
    } catch (err) {
      if (seq === albumSeqRef.current) setAlbumError({ ref: String(id), updateUrl: false, message: `More photos could not be loaded: ${err.message}` });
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
    const onKey = (e) => {
      if (e.key === 'Escape') setSlideIdx(null);
      if (e.key === 'ArrowRight') setSlideIdx((i) => (i === null ? null : (i + 1) % Math.max(1, photos.length)));
      if (e.key === 'ArrowLeft') setSlideIdx((i) => (i === null ? null : (i - 1 + photos.length) % Math.max(1, photos.length)));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [slideIdx, photos.length]);

  const handleLike = async (photo) => {
    if (!photo || likedIds.has(photo.id)) return;
    try {
      const res = await publicRequest(`/api/gallery/public/photos/${photo.id}/like`, { method: 'POST' });
      if (!res.ok) return;
      const updated = await res.json();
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
  const shownSlideRef = useRef(null);
  useEffect(() => {
    const before = shownSlideRef.current;
    shownSlideRef.current = slideIdx;
    const photo = slideIdx === null ? null : photos[slideIdx];
    setSlideSpoken(photo && before !== null && before !== slideIdx
      ? `Photo ${slideIdx + 1} of ${photos.length}: ${photo.title}. ${photo.alt_text || ''}`.trim()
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
        {me && (me.permissions || []).some((p) => p === '*' || p === 'gallery.manage') && (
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
        <div className="card">
          <div className="between wraps-head">
            <div className="cluster-center">
              <button type="button" className="btn sm" onClick={() => openAlbum('')}>
                <span aria-hidden="true">←</span> All Albums
              </button>
              <h2 ref={albumHeadingRef} tabIndex={-1} className="card-title">{selectedAlbum.title}</h2>
              <span className="badge">{Math.max(selectedAlbum.photo_count || 0, photos.length)} photo{photos.length === 1 ? '' : 's'}</span>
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
            <div className="svc-photo-grid">
              {photos.map((p, idx) => (
                <div key={p.id} className="item-card stack-sm">
                  <button
                    type="button"
                    onClick={() => setSlideIdx(idx)}
                    aria-label={`Open slideshow for ${p.title}`}
                    className="svc-photo-button"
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
        <div className="svc-album-grid">
          {albums.map((alb) => (
            <div key={alb.id} className="card stack-md">
              {alb.cover_image_url ? (
                <img
                  src={alb.cover_image_url}
                  alt={`${alb.title} cover`}
                  className="svc-photo"
                />
              ) : (
                <div
                  className="tone-neutral svc-photo svc-photo-empty small-text"
                >
                  No Cover Photo
                </div>
              )}
              <div className="between">
                <h2 className="card-title">{alb.title}</h2>
                <span className="badge">{alb.photo_count} photo{alb.photo_count === 1 ? '' : 's'}</span>
              </div>
              {alb.description && <p className="muted small-text flush">{alb.description}</p>}
              <button
                type="button"
                className="btn sm primary svc-tile-action"
                aria-label={`Open Album: ${alb.title}`}
                onClick={() => openAlbum(alb.slug || String(alb.id))}
              >
                Open Album <span aria-hidden="true">→</span>
              </button>
            </div>
          ))}
        </div>
      )}

      {activePhoto && (
        <ModalDialog
          className="modal-backdrop"
          ariaLabel={`Slideshow: ${activePhoto.title}`}
          onClose={() => setSlideIdx(null)}
        >
          <div className="modal-card svc-lightbox">
            {/* Inside the dialog, and mounted before the first change. */}
            <div className="sr-only" role="status" data-testid="slide-status">{slideSpoken}</div>
            <div className="between gap-below-sm">
              <strong>
                {activePhoto.title} ({slideIdx + 1} / {photos.length})
              </strong>
              <button type="button" className="btn sm" onClick={() => setSlideIdx(null)}>
                Close (Esc)
              </button>
            </div>
            <div className="svc-stage">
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
      )}
      {confirmDialog}
    </div>
  );
}
