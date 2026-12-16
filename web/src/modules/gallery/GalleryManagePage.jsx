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
import { api, formatDate } from '../../core/api.js';
import { useConfirmDialog, confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';

const EMPTY_ALBUM = {
  title: '',
  description: '',
  sort_order: 0,
  is_public: true,
  allow_likes: true,
};

const EMPTY_PHOTO_FORM = {
  title: '',
  alt_text: '',
  caption: '',
  credit: '',
  is_published: true,
  publish_at: '',
  expires_at: '',
  set_as_cover: false,
};

export default function GalleryManagePage() {
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const [albums, setAlbums] = useState([]);
  const [selectedAlbumId, setSelectedAlbumId] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  // Album create/edit
  const [editingAlbumId, setEditingAlbumId] = useState(null);
  const [albumForm, setAlbumForm] = useState({ ...EMPTY_ALBUM });

  // Photo upload
  const [photoFile, setPhotoFile] = useState(null);
  const [photoForm, setPhotoForm] = useState({ ...EMPTY_PHOTO_FORM });

  // Photo edit
  const [editingPhoto, setEditingPhoto] = useState(null);

  const loadAlbums = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api('/api/gallery/albums');
      const arr = Array.isArray(list) ? list : [];
      setAlbums(arr);
      if (selectedAlbumId && !arr.some((a) => a.id === selectedAlbumId)) {
        setSelectedAlbumId(null);
      }
    } catch (err) {
      showToast(err.message || 'Failed to load photo albums', 'error');
    } finally {
      setLoading(false);
    }
  }, [selectedAlbumId, showToast]);

  const loadPhotos = useCallback(async (albumId) => {
    if (!albumId) {
      setPhotos([]);
      return;
    }
    try {
      const list = await api(`/api/gallery/photos?album_id=${albumId}`);
      setPhotos(Array.isArray(list) ? list : []);
    } catch (err) {
      showToast(err.message || 'Failed to load album photos', 'error');
    }
  }, [showToast]);

  useEffect(() => {
    loadAlbums();
  }, [loadAlbums]);

  useEffect(() => {
    loadPhotos(selectedAlbumId);
  }, [selectedAlbumId, loadPhotos]);

  const selectedAlbum = albums.find((a) => a.id === selectedAlbumId) || null;

  const saveAlbum = async (e) => {
    e.preventDefault();
    if (!albumForm.title.trim()) {
      showToast('Album title is required', 'error');
      return;
    }
    setBusy(true);
    try {
      const payload = {
        title: albumForm.title.trim(),
        description: albumForm.description.trim(),
        sort_order: Number(albumForm.sort_order) || 0,
        is_public: Boolean(albumForm.is_public),
        allow_likes: Boolean(albumForm.allow_likes),
      };
      if (editingAlbumId) {
        await api(`/api/gallery/albums/${editingAlbumId}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        showToast('Album updated', 'ok');
      } else {
        const created = await api('/api/gallery/albums', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Album created', 'ok');
        if (created?.id) setSelectedAlbumId(created.id);
      }
      setEditingAlbumId(null);
      setAlbumForm({ ...EMPTY_ALBUM });
      await loadAlbums();
    } catch (err) {
      showToast(err.message || 'Failed to save album', 'error');
    } finally {
      setBusy(false);
    }
  };

  const deleteAlbum = async (album) => {
    if (!(await confirmAction(`Delete album "${album.title}" and all its photos?`))) return;
    setBusy(true);
    try {
      await api(`/api/gallery/albums/${album.id}`, { method: 'DELETE' });
      showToast('Album deleted', 'ok');
      if (selectedAlbumId === album.id) setSelectedAlbumId(null);
      await loadAlbums();
    } catch (err) {
      showToast(err.message || 'Failed to delete album', 'error');
    } finally {
      setBusy(false);
    }
  };

  const uploadPhoto = async (e) => {
    e.preventDefault();
    if (!selectedAlbumId || !photoFile) {
      showToast('Please choose an image file to upload', 'error');
      return;
    }
    if (!photoForm.alt_text.trim()) {
      showToast('Alternative (Alt) Text is required for WCAG accessibility', 'error');
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', photoFile);
      fd.append('title', photoForm.title.trim());
      fd.append('alt_text', photoForm.alt_text.trim());
      fd.append('caption', photoForm.caption.trim());
      fd.append('credit', photoForm.credit.trim());
      fd.append('is_published', photoForm.is_published ? 'true' : 'false');
      if (photoForm.publish_at) fd.append('publish_at', photoForm.publish_at);
      if (photoForm.expires_at) fd.append('expires_at', photoForm.expires_at);
      fd.append('set_as_cover', photoForm.set_as_cover ? 'true' : 'false');
      await api(`/api/gallery/albums/${selectedAlbumId}/photos`, {
        method: 'POST',
        body: fd,
      });
      showToast('Photo uploaded to album', 'ok');
      setPhotoFile(null);
      setPhotoForm({ ...EMPTY_PHOTO_FORM });
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      showToast(err.message || 'Failed to upload photo', 'error');
    } finally {
      setBusy(false);
    }
  };

  const savePhotoEdit = async (e) => {
    e.preventDefault();
    if (!editingPhoto) return;
    if (!editingPhoto.alt_text.trim()) {
      showToast('Alternative (Alt) Text cannot be empty', 'error');
      return;
    }
    setBusy(true);
    try {
      await api(`/api/gallery/photos/${editingPhoto.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          title: editingPhoto.title.trim(),
          alt_text: editingPhoto.alt_text.trim(),
          caption: editingPhoto.caption.trim(),
          credit: editingPhoto.credit.trim(),
          is_published: Boolean(editingPhoto.is_published),
          expires_at: editingPhoto.expires_at || '',
        }),
      });
      showToast('Photo details updated', 'ok');
      setEditingPhoto(null);
      await loadPhotos(selectedAlbumId);
    } catch (err) {
      showToast(err.message || 'Failed to update photo', 'error');
    } finally {
      setBusy(false);
    }
  };

  const setAlbumCover = async (photoId) => {
    if (!selectedAlbumId) return;
    try {
      await api(`/api/gallery/albums/${selectedAlbumId}`, {
        method: 'PATCH',
        body: JSON.stringify({ cover_photo_id: photoId }),
      });
      showToast('Album cover updated', 'ok');
      await loadAlbums();
    } catch (err) {
      showToast(err.message || 'Failed to set cover photo', 'error');
    }
  };

  const deletePhoto = async (photo) => {
    if (!(await confirmAction(`Delete photo "${photo.title}"?`))) return;
    try {
      await api(`/api/gallery/photos/${photo.id}`, { method: 'DELETE' });
      showToast('Photo deleted', 'ok');
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      showToast(err.message || 'Failed to delete photo', 'error');
    }
  };

  const copyMarkdown = async (photo) => {
    const md = `![${photo.alt_text}](${photo.image_url})`;
    try {
      await navigator.clipboard.writeText(md);
      showToast('Copied image Markdown for Blog Posts & Pages', 'ok');
    } catch {
      await askConfirm({
        title: 'Copy Image Markdown',
        message: 'Clipboard access is unavailable. Copy the Markdown below:',
        promptLabel: 'Image Markdown',
        promptDefault: md,
        confirmLabel: 'Done',
        cancelLabel: 'Close',
      });
    }
  };

  return (
    <section id="section-gallery-manage">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Photo Gallery</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Organize municipal photos into public albums with accessible alt text, captions, credits, display dates, and slideshows.
          </p>
        </div>
        <a href="/#gallery" target="_blank" rel="noreferrer" className="btn sm">
          View Public Gallery →
        <span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="card" style={{ marginBottom: '1rem' }}>
        <h2 style={{ marginTop: 0 }}>{editingAlbumId ? 'Edit Album' : 'Create Photo Album'}</h2>
        <form onSubmit={saveAlbum}>
          <div className="row">
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="gal-album-title">Album Title *</label>
              <input
                id="gal-album-title"
                required
                placeholder="e.g. Summer Concert Series 2026"
                value={albumForm.title}
                onChange={(e) => setAlbumForm((f) => ({ ...f, title: e.target.value }))}
              />
            </div>
            <div className="field" style={{ width: 120 }}>
              <label htmlFor="gal-album-sort">Sort Order</label>
              <input
                id="gal-album-sort"
                type="number"
                value={albumForm.sort_order}
                onChange={(e) => setAlbumForm((f) => ({ ...f, sort_order: e.target.value }))}
              />
            </div>
          </div>
          <div className="field">
            <label htmlFor="gal-album-desc">Description</label>
            <input
              id="gal-album-desc"
              placeholder="Short summary shown under the album title"
              value={albumForm.description}
              onChange={(e) => setAlbumForm((f) => ({ ...f, description: e.target.value }))}
            />
          </div>
          <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto' }}
                checked={albumForm.is_public}
                onChange={(e) => setAlbumForm((f) => ({ ...f, is_public: e.target.checked }))}
              />
              Show on Public Gallery
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto' }}
                checked={albumForm.allow_likes}
                onChange={(e) => setAlbumForm((f) => ({ ...f, allow_likes: e.target.checked }))}
              />
              Allow Thumbs-Up Favorites
            </label>
          </div>
          <div className="actions">
            <button type="submit" className="btn primary" disabled={busy}>
              {editingAlbumId ? 'Save Album' : '+ Create Album'}
            </button>
            {editingAlbumId && (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setEditingAlbumId(null);
                  setAlbumForm({ ...EMPTY_ALBUM });
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>

      <div className="card" style={{ marginBottom: '1rem' }}>
        <h2 style={{ marginTop: 0 }}>Albums ({albums.length})</h2>
        {loading ? (
          <p className="muted">Loading albums…</p>
        ) : albums.length === 0 ? (
          <p className="muted">No photo albums yet. Create one above to start uploading pictures.</p>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: '.75rem' }}>
            {albums.map((alb) => (
              <div
                key={alb.id}
                className="item-card"
                style={{
                  borderColor: selectedAlbumId === alb.id ? 'var(--cd-primary)' : undefined,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '.45rem',
                }}
              >
                {alb.cover_image_url && (
                  <img
                    src={alb.cover_image_url}
                    alt={`${alb.title} cover`}
                    style={{ width: '100%', height: 130, objectFit: 'cover', borderRadius: 6 }}
                  />
                )}
                <div className="between">
                  <strong>{alb.title}</strong>
                  <span className="badge">{alb.photo_count} photo{alb.photo_count === 1 ? '' : 's'}</span>
                </div>
                {alb.description && <div className="muted" style={{ fontSize: '.84rem' }}>{alb.description}</div>}
                <div style={{ fontSize: '.78rem' }} className="muted">
                  {alb.is_public ? 'Public' : 'Hidden'} · {alb.allow_likes ? 'Thumbs-up enabled' : 'Likes off'}
                </div>
                <div className="actions" style={{ marginTop: 'auto' }}>
                  <button
                    type="button"
                    className={`btn sm${selectedAlbumId === alb.id ? ' primary' : ''}`}
                    onClick={() => setSelectedAlbumId(alb.id)}
                  >
                    {selectedAlbumId === alb.id ? 'Managing Photos' : 'Manage Photos'}
                  </button>
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`Edit album ${alb.title}`}
                    onClick={() => {
                      setEditingAlbumId(alb.id);
                      setAlbumForm({
                        title: alb.title,
                        description: alb.description || '',
                        sort_order: alb.sort_order || 0,
                        is_public: alb.is_public,
                        allow_likes: alb.allow_likes,
                      });
                    }}
                  >
                    Edit
                  </button>
                  <button type="button" className="btn sm danger" onClick={() => deleteAlbum(alb)}>
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {selectedAlbum && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Photos in &ldquo;{selectedAlbum.title}&rdquo;</h2>
          <form onSubmit={uploadPhoto} style={{ padding: '.85rem', background: '#f8fafc', borderRadius: 8, border: '1px solid #e2e8f0', marginBottom: '1rem' }}>
            <h3 style={{ margin: '0 0 .55rem', fontSize: '1rem' }}>Upload Picture</h3>
            <div className="row">
              <div className="field" style={{ flex: 1, minWidth: 220 }}>
                <label htmlFor="gal-photo-file">Image File (PNG, JPEG, GIF, WebP) *</label>
                <input aria-required="true"
                  id="gal-photo-file"
                  type="file"
                  accept="image/png,image/jpeg,image/gif,image/webp"
                  onChange={(e) => setPhotoFile(e.target.files?.[0] || null)}
                />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 200 }}>
                <label htmlFor="gal-photo-title">Photo Name / Title</label>
                <input
                  id="gal-photo-title"
                  placeholder="e.g. Lakefront Pavilion Ribbon Cutting"
                  value={photoForm.title}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, title: e.target.value }))}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="gal-photo-alt">Alternative (Alt) Text * (Required for screen readers &amp; WCAG 2.1 AA)</label>
              <input
                id="gal-photo-alt"
                required
                placeholder="Describe what is visible in the photo, e.g. Mayor and residents cutting a red ribbon at the park pavilion"
                value={photoForm.alt_text}
                onChange={(e) => setPhotoForm((f) => ({ ...f, alt_text: e.target.value }))}
              />
            </div>
            <div className="row">
              <div className="field" style={{ flex: 2, minWidth: 220 }}>
                <label htmlFor="gal-photo-caption">Caption (optional)</label>
                <input
                  id="gal-photo-caption"
                  placeholder="Displayed below the photo in slideshow view"
                  value={photoForm.caption}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, caption: e.target.value }))}
                />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="gal-photo-credit">Photographer Credit (optional)</label>
                <input
                  id="gal-photo-credit"
                  placeholder="e.g. Photo by Jane Doe"
                  value={photoForm.credit}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, credit: e.target.value }))}
                />
              </div>
            </div>
            <div className="row">
              <div className="field" style={{ minWidth: 190 }}>
                <label htmlFor="gal-photo-start">Start Display Date/Time</label>
                <input
                  id="gal-photo-start"
                  type="datetime-local"
                  value={photoForm.publish_at}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, publish_at: e.target.value }))}
                />
              </div>
              <div className="field" style={{ minWidth: 170 }}>
                <label htmlFor="gal-photo-stop">Stop Display Date (optional)</label>
                <input
                  id="gal-photo-stop"
                  type="date"
                  value={photoForm.expires_at}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, expires_at: e.target.value }))}
                />
              </div>
            </div>
            <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={photoForm.is_published}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, is_published: e.target.checked }))}
                />
                Published
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={photoForm.set_as_cover}
                  onChange={(e) => setPhotoForm((f) => ({ ...f, set_as_cover: e.target.checked }))}
                />
                Set as Album Cover
              </label>
            </div>
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? 'Uploading…' : '+ Upload Photo'}
            </button>
          </form>

          {editingPhoto && (
            <form onSubmit={savePhotoEdit} style={{ padding: '.85rem', background: '#eff6ff', borderRadius: 8, border: '1px solid var(--cd-primary)', marginBottom: '1rem' }}>
              <h3 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Edit Photo: {editingPhoto.title}</h3>
              <div className="row">
                <div className="field" style={{ flex: 1 }}>
                  <label htmlFor="edit-photo-title">Photo Name</label>
                  <input
                    id="edit-photo-title"
                    value={editingPhoto.title}
                    onChange={(e) => setEditingPhoto((p) => ({ ...p, title: e.target.value }))}
                  />
                </div>
                <div className="field" style={{ flex: 1 }}>
                  <label htmlFor="edit-photo-credit">Credit</label>
                  <input
                    id="edit-photo-credit"
                    value={editingPhoto.credit}
                    onChange={(e) => setEditingPhoto((p) => ({ ...p, credit: e.target.value }))}
                  />
                </div>
              </div>
              <div className="field">
                <label htmlFor="edit-photo-alt">Alt Text *</label>
                <input
                  id="edit-photo-alt"
                  required
                  value={editingPhoto.alt_text}
                  onChange={(e) => setEditingPhoto((p) => ({ ...p, alt_text: e.target.value }))}
                />
              </div>
              <div className="row">
                <div className="field" style={{ flex: 2 }}>
                  <label htmlFor="edit-photo-caption">Caption</label>
                  <input
                    id="edit-photo-caption"
                    value={editingPhoto.caption}
                    onChange={(e) => setEditingPhoto((p) => ({ ...p, caption: e.target.value }))}
                  />
                </div>
                <div className="field">
                  <label htmlFor="edit-photo-stop">Stop Display Date</label>
                  <input
                    id="edit-photo-stop"
                    type="date"
                    value={editingPhoto.expires_at || ''}
                    onChange={(e) => setEditingPhoto((p) => ({ ...p, expires_at: e.target.value }))}
                  />
                </div>
              </div>
              <div className="actions">
                <button type="submit" className="btn sm primary" disabled={busy}>Save Photo</button>
                <button type="button" className="btn sm" onClick={() => setEditingPhoto(null)}>Cancel</button>
              </div>
            </form>
          )}

          {photos.length === 0 ? (
            <p className="muted">No photos in this album yet.</p>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: '.75rem' }}>
              {photos.map((p) => {
                const isCover = selectedAlbum.cover_photo_id === p.id;
                return (
                  <div key={p.id} className="item-card" style={{ display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
                    <img
                      src={p.image_url}
                      alt={p.alt_text}
                      style={{ width: '100%', height: 150, objectFit: 'cover', borderRadius: 6 }}
                    />
                    <div className="between">
                      <strong style={{ fontSize: '.92rem' }}>{p.title}</strong>
                      {isCover && <span className="badge">Cover</span>}
                    </div>
                    <div className="muted" style={{ fontSize: '.78rem' }}>Alt: {p.alt_text}</div>
                    {p.caption && <div style={{ fontSize: '.82rem' }}>{p.caption}</div>}
                    {p.credit && <div className="muted" style={{ fontSize: '.76rem' }}>Credit: {p.credit}</div>}
                    <div className="muted" style={{ fontSize: '.75rem' }}>
                      👍 {p.likes_count || 0} · {p.is_published ? 'Published' : 'Draft'}
                      {p.expires_at ? ` · Stops ${formatDate(p.expires_at)}` : ''}
                    </div>
                    <div className="actions" style={{ marginTop: 'auto', flexWrap: 'wrap' }}>
                      {!isCover && (
                        <button type="button" className="btn sm" onClick={() => setAlbumCover(p.id)}>
                          Set Cover
                        </button>
                      )}
                      <button type="button" className="btn sm" onClick={() => copyMarkdown(p)}>
                        Copy for Blog
                      </button>
                      <button type="button" className="btn sm" aria-label={`Edit photo ${p.title || p.id}`} onClick={() => setEditingPhoto({ ...p, expires_at: p.expires_at ? p.expires_at.slice(0, 10) : '' })}>
                        Edit
                      </button>
                      <button type="button" className="btn sm danger" aria-label={`Delete photo ${p.title || p.id}`} onClick={() => deletePhoto(p)}>
                        Delete
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
      {confirmDialog}
    </section>
  );
}
