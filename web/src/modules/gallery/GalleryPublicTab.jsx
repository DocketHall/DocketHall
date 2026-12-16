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

import React, { useCallback, useEffect, useState } from 'react';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';

export default function GalleryPublicTab({ me = null, initialAlbumSlug = '', onSlugChange }) {
  const [albums, setAlbums] = useState([]);
  const [selectedAlbum, setSelectedAlbum] = useState(null);
  const [slideIdx, setSlideIdx] = useState(null);
  const [loading, setLoading] = useState(true);
  const [likedIds, setLikedIds] = useState(() => new Set());
  const [shareMsg, setShareMsg] = useState('');
  const { askConfirm, confirmDialog } = useConfirmDialog();

  const loadAlbums = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/gallery/public/albums');
      if (res.ok) {
        const data = await res.json();
        setAlbums(Array.isArray(data) ? data : []);
      } else {
        setAlbums([]);
      }
    } catch {
      setAlbums([]);
    } finally {
      setLoading(false);
    }
  }, []);

  const openAlbum = useCallback(async (slugOrId, updateUrl = true) => {
    if (!slugOrId) {
      setSelectedAlbum(null);
      setSlideIdx(null);
      if (updateUrl && onSlugChange) onSlugChange('');
      return;
    }
    try {
      const res = await fetch(`/api/gallery/public/albums/${encodeURIComponent(slugOrId)}`);
      if (!res.ok) return;
      const data = await res.json();
      setSelectedAlbum(data);
      setSlideIdx(null);
      if (updateUrl && onSlugChange) onSlugChange(data.slug || String(data.id));
    } catch {
      // ignore network failure
    }
  }, [onSlugChange]);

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

  const photos = selectedAlbum?.photos || [];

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
      const res = await fetch(`/api/gallery/public/photos/${photo.id}/like`, { method: 'POST' });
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

  const activePhoto = slideIdx !== null && photos[slideIdx] ? photos[slideIdx] : null;

  return (
    <div id="tab-gallery">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Photo Gallery</h2>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Explore municipal event albums, parks, facilities, and community highlights.
          </p>
        </div>
        {me && (me.permissions || []).some((p) => p === '*' || p === 'gallery.manage') && (
          <a href="/app/gallery-manage" className="btn sm">Manage Photo Gallery <span aria-hidden="true">→</span></a>
        )}
      </div>

      {selectedAlbum ? (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', flexWrap: 'wrap' }}>
              <button type="button" className="btn sm" onClick={() => openAlbum('')}>
                <span aria-hidden="true">←</span> All Albums
              </button>
              <h3 style={{ margin: 0 }}>{selectedAlbum.title}</h3>
              <span className="badge">{photos.length} photo{photos.length === 1 ? '' : 's'}</span>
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
            <p className="muted" style={{ marginTop: 0 }}>{selectedAlbum.description}</p>
          )}

          {photos.length === 0 ? (
            <p className="muted">No published photos in this album yet.</p>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '.75rem' }}>
              {photos.map((p, idx) => (
                <div key={p.id} className="item-card" style={{ display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
                  <button
                    type="button"
                    onClick={() => setSlideIdx(idx)}
                    aria-label={`Open slideshow for ${p.title}`}
                    style={{ border: 0, padding: 0, background: 'transparent', cursor: 'pointer', textAlign: 'left' }}
                  >
                    <img
                      src={p.image_url}
                      alt={p.alt_text}
                      style={{ width: '100%', height: 160, objectFit: 'cover', borderRadius: 6, display: 'block' }}
                    />
                  </button>
                  <strong style={{ fontSize: '.92rem' }}>{p.title}</strong>
                  {p.caption && <div className="muted" style={{ fontSize: '.82rem' }}>{p.caption}</div>}
                  {p.credit && <div className="muted" style={{ fontSize: '.75rem' }}>Credit: {p.credit}</div>}
                  <div className="between" style={{ marginTop: 'auto', paddingTop: '.25rem' }}>
                    <button type="button" className="btn sm" aria-label={`View photo ${p.title || idx + 1}`} onClick={() => setSlideIdx(idx)}>
                      View
                    </button>
                    {selectedAlbum.allow_likes && (
                      <button
                        type="button"
                        className="btn sm"
                        disabled={likedIds.has(p.id)}
                        onClick={() => handleLike(p)}
                        aria-label={`Like ${p.title} (${p.likes_count || 0})`}
                      >
                        <span aria-hidden="true">👍</span> {p.likes_count || 0}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : loading ? (
        <div className="card"><p className="muted">Loading photo albums…</p></div>
      ) : albums.length === 0 ? (
        <div className="card"><p className="muted">No public photo albums available yet.</p></div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: '.85rem' }}>
          {albums.map((alb) => (
            <div key={alb.id} className="card" style={{ display: 'flex', flexDirection: 'column', gap: '.5rem', marginBottom: 0 }}>
              {alb.cover_image_url ? (
                <img
                  src={alb.cover_image_url}
                  alt={`${alb.title} cover`}
                  style={{ width: '100%', height: 170, objectFit: 'cover', borderRadius: 6 }}
                />
              ) : (
                <div
                  style={{
                    width: '100%', height: 170, borderRadius: 6,
                    background: '#f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'center',
                    color: '#475569', fontSize: '.9rem',
                  }}
                >
                  No Cover Photo
                </div>
              )}
              <div className="between">
                <h3 style={{ margin: 0, fontSize: '1.05rem' }}>{alb.title}</h3>
                <span className="badge">{alb.photo_count} photo{alb.photo_count === 1 ? '' : 's'}</span>
              </div>
              {alb.description && <p className="muted" style={{ margin: 0, fontSize: '.86rem' }}>{alb.description}</p>}
              <button
                type="button"
                className="btn sm primary"
                aria-label={`Open Album: ${alb.title}`}
                style={{ marginTop: 'auto', alignSelf: 'flex-start' }}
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
          <div className="modal-card" style={{ maxWidth: 860, width: '95vw', maxHeight: '92vh', overflowY: 'auto' }}>
            <div className="between" style={{ marginBottom: '.5rem' }}>
              <strong>
                {activePhoto.title} ({slideIdx + 1} / {photos.length})
              </strong>
              <button type="button" className="btn sm" onClick={() => setSlideIdx(null)}>
                Close (Esc)
              </button>
            </div>
            <div style={{ textAlign: 'center', background: '#0f172a', borderRadius: 8, padding: '.5rem', marginBottom: '.65rem' }}>
              <img
                src={activePhoto.image_url}
                alt={activePhoto.alt_text}
                style={{ maxWidth: '100%', maxHeight: '62vh', objectFit: 'contain', borderRadius: 4 }}
              />
            </div>
            {activePhoto.caption && <p style={{ margin: '0 0 .35rem' }}>{activePhoto.caption}</p>}
            {activePhoto.credit && <p className="muted" style={{ margin: '0 0 .5rem', fontSize: '.82rem' }}>Photo Credit: {activePhoto.credit}</p>}
            <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem' }}>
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
                  <button
                    type="button"
                    className="btn sm"
                    disabled={likedIds.has(activePhoto.id)}
                    onClick={() => handleLike(activePhoto)}
                  >
                    <span aria-hidden="true">👍</span> Like ({activePhoto.likes_count || 0})
                  </button>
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
