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
      <div className="between u-margin-bottom-1rem u-flex-wrap-wrap u-gap-0p5rem">
        <p className="muted u-margin-0">
          Explore municipal event albums, parks, facilities, and community highlights.
        </p>
        {me && (me.permissions || []).some((p) => p === '*' || p === 'gallery.manage') && (
          <a href="/app/gallery-manage" className="btn sm">Manage Photo Gallery <span aria-hidden="true">→</span></a>
        )}
      </div>

      {albumError && (
        <div role="alert" className="error-msg u-margin-bottom-0p75rem">
          {albumError.message}{' '}
          <button type="button" className="btn sm" onClick={() => openAlbum(albumError.ref, albumError.updateUrl)}>Try Again</button>
        </div>
      )}

      {selectedAlbum ? (
        <div className="card">
          <div className="between u-margin-bottom-0p75rem u-flex-wrap-wrap u-gap-0p5rem">
            <div className="u-display-flex u-align-items-center u-gap-0p6rem u-flex-wrap-wrap">
              <button type="button" className="btn sm" onClick={() => openAlbum('')}>
                <span aria-hidden="true">←</span> All Albums
              </button>
              <h2 ref={albumHeadingRef} tabIndex={-1} className="u-margin-0 u-font-size-1p17rem">{selectedAlbum.title}</h2>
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
            <p className="muted u-margin-top-0">{selectedAlbum.description}</p>
          )}

          {photos.length === 0 ? (
            <EmptyState>No published photos in this album yet.</EmptyState>
          ) : (
            <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-220px-1fr u-gap-0p75rem">
              {photos.map((p, idx) => (
                <div key={p.id} className="item-card u-display-flex u-flex-direction-column u-gap-0p35rem">
                  <button
                    type="button"
                    onClick={() => setSlideIdx(idx)}
                    aria-label={`Open slideshow for ${p.title}`}
                    className="u-border-0 u-padding-0 u-background-transparent u-cursor-pointer u-text-align-left"
                  >
                    <img
                      src={p.image_url}
                      alt={p.alt_text}
                      className="u-width-100pct u-height-160px u-object-fit-cover u-border-radius-6px u-display-block"
                    />
                  </button>
                  <strong className="u-font-size-0p92rem">{p.title}</strong>
                  {p.caption && <div className="muted u-font-size-0p82rem">{p.caption}</div>}
                  {p.credit && <div className="muted u-font-size-0p75rem">Credit: {p.credit}</div>}
                  <div className="between u-margin-top-auto u-padding-top-0p25rem">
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
            <BusyButton className="btn sm" style={{ marginTop: '.75rem' }} busy={moreBusy} onClick={loadMorePhotos}>
              {moreBusy ? 'Loading…' : `Show More Photos (${photos.length} of ${selectedAlbum.photo_count} shown)`}
            </BusyButton>
          )}
        </div>
      ) : listError ? (
        <div className="card">
          <div role="alert" className="error-msg u-margin-0">
            Photo albums could not be loaded: {listError}{' '}
            <button type="button" className="btn sm" onClick={loadAlbums}>Try Again</button>
          </div>
        </div>
      ) : loading ? (
        <div className="card"><LoadingSkeleton variant="table" label="Loading photo albums…" /></div>
      ) : albums.length === 0 ? (
        <div className="card"><EmptyState>No public photo albums available yet.</EmptyState></div>
      ) : (
        <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-0p85rem">
          {albums.map((alb) => (
            <div key={alb.id} className="card u-display-flex u-flex-direction-column u-gap-0p5rem u-margin-bottom-0">
              {alb.cover_image_url ? (
                <img
                  src={alb.cover_image_url}
                  alt={`${alb.title} cover`}
                  className="u-width-100pct u-height-170px u-object-fit-cover u-border-radius-6px"
                />
              ) : (
                <div
                  className="u-width-100pct u-height-170px u-border-radius-6px u-background-slate-100 u-display-flex u-align-items-center u-justify-content-center u-color-slate-600 u-font-size-0p9rem"
                >
                  No Cover Photo
                </div>
              )}
              <div className="between">
                <h2 className="u-margin-0 u-font-size-1p05rem">{alb.title}</h2>
                <span className="badge">{alb.photo_count} photo{alb.photo_count === 1 ? '' : 's'}</span>
              </div>
              {alb.description && <p className="muted u-margin-0 u-font-size-0p86rem">{alb.description}</p>}
              <button
                type="button"
                className="btn sm primary u-margin-top-auto u-align-self-flex-start"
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
          <div className="modal-card u-max-width-860px u-width-95vw u-max-height-92vh u-overflow-y-auto">
            {/* Inside the dialog, and mounted before the first change. */}
            <div className="sr-only" role="status" data-testid="slide-status">{slideSpoken}</div>
            <div className="between u-margin-bottom-0p5rem">
              <strong>
                {activePhoto.title} ({slideIdx + 1} / {photos.length})
              </strong>
              <button type="button" className="btn sm" onClick={() => setSlideIdx(null)}>
                Close (Esc)
              </button>
            </div>
            <div className="u-text-align-center u-background-slate-900 u-border-radius-8px u-padding-0p5rem u-margin-bottom-0p65rem">
              <img
                src={activePhoto.image_url}
                alt={activePhoto.alt_text}
                className="u-max-width-100pct u-max-height-62vh u-object-fit-contain u-border-radius-4px"
              />
            </div>
            {activePhoto.caption && <p className="u-margin-0-0-0p35rem">{activePhoto.caption}</p>}
            {activePhoto.credit && <p className="muted u-margin-0-0-0p5rem u-font-size-0p82rem">Photo Credit: {activePhoto.credit}</p>}
            <div className="between u-flex-wrap-wrap u-gap-0p5rem">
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
