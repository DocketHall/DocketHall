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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api, formatDate } from '../../core/api.js';
import CreatePanel from '../../core/CreatePanel.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useConfirmDialog, confirmAction } from '../../core/ConfirmDialog.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { changedFields, toDatetimeLocalValue } from '../../core/formFields.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useLoad } from '../../core/useLoad.js';
import { useUrlItemId } from '../../core/useUrlTab.js';
import RowActions from '../../core/RowActions.jsx';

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

function albumPayload(form) {
  return {
    title: form.title.trim(),
    description: (form.description || '').trim(),
    sort_order: Number(form.sort_order) || 0,
    is_public: Boolean(form.is_public),
    allow_likes: Boolean(form.allow_likes),
  };
}

function photoToForm(p) {
  return {
    id: p.id,
    title: p.title || '',
    alt_text: p.alt_text || '',
    caption: p.caption || '',
    credit: p.credit || '',
    is_published: Boolean(p.is_published),
    publish_at: toDatetimeLocalValue(p.publish_at),
    expires_at: (p.expires_at || '').slice(0, 10),
  };
}

function photoPayload(form) {
  return {
    title: form.title.trim(),
    alt_text: form.alt_text.trim(),
    caption: form.caption.trim(),
    credit: form.credit.trim(),
    is_published: Boolean(form.is_published),
    publish_at: form.publish_at ? new Date(form.publish_at).toISOString() : null,
    expires_at: form.expires_at || null,
  };
}

function photoStatus(p) {
  if (!p.is_published) return 'Draft';
  if (p.publish_at && new Date(p.publish_at) > new Date()) return `Scheduled for ${formatDate(p.publish_at)}`;
  return 'Published';
}

export default function GalleryManagePage({ initialAlbumId = null }) {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const [albums, setAlbums] = useState([]);
  const [selectedAlbumId, setSelectedAlbumId] = useUrlItemId('gallery-manage', initialAlbumId);
  const photosHeadingRef = useViewFocus(selectedAlbumId, { ready: Boolean(selectedAlbumId) });
  const [uploadError, setUploadError] = useState(null);
  useEffect(() => { setUploadError(null); }, [selectedAlbumId]);
  const [photos, setPhotos] = useState([]);
  const photosPg = usePagination(photos, 50);
  const [photosError, setPhotosError] = useState('');
  const [busy, setBusy] = useState(false);

  // Album create/edit
  const [editingAlbumId, setEditingAlbumId] = useState(null);
  const albumHeadingRef = useViewFocus(editingAlbumId);
  const [albumError, setAlbumError] = useState(null);
  useEffect(() => { setAlbumError(null); }, [editingAlbumId]);
  const [editingAlbum, setEditingAlbum] = useState(null);
  const [albumForm, setAlbumForm] = useState({ ...EMPTY_ALBUM });

  // Photo upload
  const [photoFile, setPhotoFile] = useState(null);
  const [photoInputKey, setPhotoInputKey] = useState(0);
  const [photoForm, setPhotoForm] = useState({ ...EMPTY_PHOTO_FORM });

  // Photo edit
  const [editingPhoto, setEditingPhoto] = useState(null);
  const photoHeadingRef = useViewFocus(editingPhoto?.id);
  const [photoError, setPhotoError] = useState(null);
  useEffect(() => { setPhotoError(null); }, [editingPhoto]);

  const fetchAlbums = useCallback(async () => {
    const list = await api('/api/gallery/albums');
    const arr = Array.isArray(list) ? list : [];
    setAlbums(arr);
    if (selectedAlbumId && !arr.some((a) => a.id === selectedAlbumId)) {
      setSelectedAlbumId(null);
    }
  }, [selectedAlbumId, setSelectedAlbumId]);
  const { loading, loadError: albumsError, reload: loadAlbums } = useLoad(fetchAlbums, 'Request failed');

  const photosSeqRef = useRef(0);
  const loadPhotos = useCallback(async (albumId) => {
    const seq = ++photosSeqRef.current;
    setPhotosError('');
    if (!albumId) {
      setPhotos([]);
      return;
    }
    try {
      const list = await fetchAllPages(`/api/gallery/photos?album_id=${albumId}`);
      if (seq === photosSeqRef.current) setPhotos(list);
    } catch (err) {
      if (seq !== photosSeqRef.current) return;
      setPhotos([]);
      setPhotosError(err.message || 'Request failed');
    }
  }, []);

  useEffect(() => {
    // Never leave another album's photos under this album's title.
    setPhotos([]);
    setEditingPhoto(null);
    loadPhotos(selectedAlbumId);
  }, [selectedAlbumId, loadPhotos]);

  const selectedAlbum = albums.find((a) => a.id === selectedAlbumId) || null;

  const saveAlbum = async (e) => {
    e.preventDefault();
    setAlbumError(null);
    if (!albumForm.title.trim()) {
      setAlbumError({ message: 'Album title is required', detail: [{ loc: ['title'], msg: 'Album title is required' }] });
      return;
    }
    setBusy(true);
    try {
      const payload = albumPayload(albumForm);
      if (editingAlbumId) {
        await api(`/api/gallery/albums/${editingAlbumId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, albumPayload(editingAlbum))),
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
      setAlbumError(err);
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
    setUploadError(null);
    if (!selectedAlbumId || !photoFile) {
      setUploadError({ message: 'Please choose an image file to upload', detail: [{ loc: ['file'], msg: 'Please choose an image file to upload' }] });
      return;
    }
    if (!photoForm.alt_text.trim()) {
      setUploadError({ message: 'Alternative (Alt) Text is required for WCAG accessibility', detail: [{ loc: ['alt_text'], msg: 'Alternative (Alt) Text is required for WCAG accessibility' }] });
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
      if (photoForm.publish_at) fd.append('publish_at', new Date(photoForm.publish_at).toISOString());
      if (photoForm.expires_at) fd.append('expires_at', photoForm.expires_at);
      fd.append('set_as_cover', photoForm.set_as_cover ? 'true' : 'false');
      await api(`/api/gallery/albums/${selectedAlbumId}/photos`, {
        method: 'POST',
        body: fd,
      });
      showToast('Photo uploaded to album', 'ok');
      setPhotoFile(null);
      setPhotoInputKey((k) => k + 1);
      setPhotoForm({ ...EMPTY_PHOTO_FORM });
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      setUploadError(err);
    } finally {
      setBusy(false);
    }
  };

  const savePhotoEdit = async (e) => {
    e.preventDefault();
    setPhotoError(null);
    if (!editingPhoto) return;
    if (!editingPhoto.alt_text.trim()) {
      setPhotoError({ message: 'Alternative (Alt) Text cannot be empty', detail: [{ loc: ['alt_text'], msg: 'Alternative (Alt) Text cannot be empty' }] });
      return;
    }
    setBusy(true);
    try {
      await api(`/api/gallery/photos/${editingPhoto.id}`, {
        method: 'PATCH',
        body: JSON.stringify(changedFields(photoPayload(editingPhoto), photoPayload(photoToForm(editingPhoto.original)))),
      });
      showToast('Photo details updated', 'ok');
      setEditingPhoto(null);
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      setPhotoError(err);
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

  usePageTitle(selectedAlbum ? `Album: ${selectedAlbum.title}` : null);

  return (
    <section ref={keepRef} id="section-gallery-manage">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Albums &amp; Photos</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Organize municipal photos into public albums with accessible alt text, captions, credits, display dates, and slideshows.
          </p>
        </div>
        <a href="/#gallery" target="_blank" rel="noreferrer" className="btn sm">
          View Public Gallery →
        <span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <CreatePanel label="+ Add Album" editing={Boolean(editingAlbumId)} savedCount={albums.length}>
        <div className="card" style={{ marginBottom: '1rem' }}>
          <h2 ref={albumHeadingRef} tabIndex={-1} style={{ marginTop: 0 }}>{editingAlbumId ? 'Edit Album' : 'Create Photo Album'}</h2>
          <form onSubmit={saveAlbum}>
            <FormError error={albumError} fields={{ title: 'gal-album-title', sort_order: 'gal-album-sort', description: 'gal-album-desc' }} />
            <div className="row">
              <div className="field" style={{ flex: 2, minWidth: 220 }}>
                <label htmlFor="gal-album-title">Album Title (required)</label>
                <input
                  id="gal-album-title"
                  required
                  placeholder="e.g. Summer Concert Series 2026"
                  value={albumForm.title}
                  onChange={(e) => { const { value } = e.target; setAlbumForm((f) => ({ ...f, title: value })); }}
                />
              </div>
              <div className="field" style={{ width: 120 }}>
                <label htmlFor="gal-album-sort">Sort Order</label>
                <input
                  id="gal-album-sort"
                  type="number"
                  value={albumForm.sort_order}
                  onChange={(e) => { const { value } = e.target; setAlbumForm((f) => ({ ...f, sort_order: value })); }}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="gal-album-desc">Description</label>
              <input
                id="gal-album-desc"
                placeholder="Short summary shown under the album title"
                value={albumForm.description}
                onChange={(e) => { const { value } = e.target; setAlbumForm((f) => ({ ...f, description: value })); }}
              />
            </div>
            <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={albumForm.is_public}
                  onChange={(e) => { const { checked } = e.target; setAlbumForm((f) => ({ ...f, is_public: checked })); }}
                />
                Show on Public Gallery
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={albumForm.allow_likes}
                  onChange={(e) => { const { checked } = e.target; setAlbumForm((f) => ({ ...f, allow_likes: checked })); }}
                />
                Allow Thumbs-Up Favorites
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={busy}>
                {editingAlbumId ? 'Save Album' : '+ Create Album'}
              </BusyButton>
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
      </CreatePanel>

      <div className="card" style={{ marginBottom: '1rem' }}>
        <h2 style={{ marginTop: 0 }}>Albums ({albums.length})</h2>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading albums…" />
        ) : albumsError ? (
          <div role="alert" className="error-msg">
            Albums could not be loaded: {albumsError}{' '}
            <button type="button" className="btn sm" onClick={loadAlbums}>Try Again</button>
          </div>
        ) : albums.length === 0 ? (
          <EmptyState>No photo albums yet. Create one above to start uploading pictures.</EmptyState>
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
                <div className="card-actions">
                  <RowActions label={`More actions for album ${alb.title}`}>
                  <button aria-pressed={selectedAlbumId === alb.id}
                    type="button"
                    className={`category-chip${selectedAlbumId === alb.id ? ' active' : ''}`} aria-pressed={selectedAlbumId === alb.id}
                    aria-label={`${selectedAlbumId === alb.id ? 'Managing Photos' : 'Manage Photos'}: ${alb.title}`}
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
                      setEditingAlbum(alb);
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
                  <button type="button" className="btn sm danger" aria-label={`Delete album ${alb.title}`} onClick={() => deleteAlbum(alb)}>
                    Delete
                  </button>
                  </RowActions>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {selectedAlbum && (
        <div className="card">
          <h2 ref={photosHeadingRef} tabIndex={-1} style={{ marginTop: 0 }}>Photos in &ldquo;{selectedAlbum.title}&rdquo;</h2>
          <form onSubmit={uploadPhoto} style={{ padding: '.85rem', background: 'var(--cd-slate-50)', borderRadius: 8, border: '1px solid var(--cd-slate-200)', marginBottom: '1rem' }}>
            <FormError error={uploadError} fields={{ title: 'gal-photo-title', alt_text: 'gal-photo-alt', caption: 'gal-photo-caption', credit: 'gal-photo-credit', publish_at: 'gal-photo-start', expires_at: 'gal-photo-stop', file: 'gal-photo-file' }} />
            <h3 style={{ margin: '0 0 .55rem', fontSize: '1rem' }}>Upload Picture</h3>
            <div className="row">
              <div className="field" style={{ flex: 1, minWidth: 220 }}>
                <label htmlFor="gal-photo-file">Image File (PNG, JPEG, GIF, WebP) *</label>
                <input aria-required="true"
                  key={photoInputKey}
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
                  onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, title: value })); }}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="gal-photo-alt">Alternative (Alt) Text * (Required for screen readers &amp; WCAG 2.1 AA) (required)</label>
              <input
                id="gal-photo-alt"
                required
                placeholder="Describe what is visible in the photo, e.g. Mayor and residents cutting a red ribbon at the park pavilion"
                value={photoForm.alt_text}
                onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, alt_text: value })); }}
              />
            </div>
            <div className="row">
              <div className="field" style={{ flex: 2, minWidth: 220 }}>
                <label htmlFor="gal-photo-caption">Caption (optional)</label>
                <input
                  id="gal-photo-caption"
                  placeholder="Displayed below the photo in slideshow view"
                  value={photoForm.caption}
                  onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, caption: value })); }}
                />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="gal-photo-credit">Photographer Credit (optional)</label>
                <input
                  id="gal-photo-credit"
                  placeholder="e.g. Photo by Jane Doe"
                  value={photoForm.credit}
                  onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, credit: value })); }}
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
                  onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, publish_at: value })); }}
                />
              </div>
              <div className="field" style={{ minWidth: 170 }}>
                <label htmlFor="gal-photo-stop">Stop Display Date (optional)</label>
                <input
                  id="gal-photo-stop"
                  type="date"
                  value={photoForm.expires_at}
                  onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, expires_at: value })); }}
                />
              </div>
            </div>
            <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={photoForm.is_published}
                  onChange={(e) => { const { checked } = e.target; setPhotoForm((f) => ({ ...f, is_published: checked })); }}
                />
                Published
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={photoForm.set_as_cover}
                  onChange={(e) => { const { checked } = e.target; setPhotoForm((f) => ({ ...f, set_as_cover: checked })); }}
                />
                Set as Album Cover
              </label>
            </div>
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? 'Uploading…' : '+ Upload Photo'}
            </BusyButton>
          </form>

          {editingPhoto && (
            <form onSubmit={savePhotoEdit} style={{ padding: '.85rem', background: 'var(--cd-blue-50)', borderRadius: 8, border: '1px solid var(--cd-primary)', marginBottom: '1rem' }}>
              <FormError error={photoError} fields={{ title: 'edit-photo-title', credit: 'edit-photo-credit', alt_text: 'edit-photo-alt', caption: 'edit-photo-caption', publish_at: 'edit-photo-start', expires_at: 'edit-photo-stop' }} />
              <h3 ref={photoHeadingRef} tabIndex={-1} style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Edit Photo: {editingPhoto.title}</h3>
              <div className="row">
                <div className="field" style={{ flex: 1 }}>
                  <label htmlFor="edit-photo-title">Photo Name</label>
                  <input
                    id="edit-photo-title"
                    value={editingPhoto.title}
                    onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p, title: value })); }}
                  />
                </div>
                <div className="field" style={{ flex: 1 }}>
                  <label htmlFor="edit-photo-credit">Credit</label>
                  <input
                    id="edit-photo-credit"
                    value={editingPhoto.credit}
                    onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p, credit: value })); }}
                  />
                </div>
              </div>
              <div className="field">
                <label htmlFor="edit-photo-alt">Alt Text (required)</label>
                <input
                  id="edit-photo-alt"
                  required
                  value={editingPhoto.alt_text}
                  onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p, alt_text: value })); }}
                />
              </div>
              <div className="row">
                <div className="field" style={{ flex: 2 }}>
                  <label htmlFor="edit-photo-caption">Caption</label>
                  <input
                    id="edit-photo-caption"
                    value={editingPhoto.caption}
                    onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p, caption: value })); }}
                  />
                </div>
                <div className="field">
                  <label htmlFor="edit-photo-start">Start Display Date/Time</label>
                  <input
                    id="edit-photo-start"
                    type="datetime-local"
                    value={editingPhoto.publish_at}
                    onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p, publish_at: value })); }}
                  />
                </div>
                <div className="field">
                  <label htmlFor="edit-photo-stop">Stop Display Date</label>
                  <input
                    id="edit-photo-stop"
                    type="date"
                    value={editingPhoto.expires_at || ''}
                    onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p, expires_at: value })); }}
                  />
                </div>
              </div>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', marginBottom: '.75rem' }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={editingPhoto.is_published}
                  onChange={(e) => { const { checked } = e.target; setEditingPhoto((p) => ({ ...p, is_published: checked })); }}
                />
                Show This Photo to the Public
              </label>
              <div className="actions">
                <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Photo</BusyButton>
                <button type="button" className="btn sm" onClick={() => setEditingPhoto(null)}>Cancel</button>
              </div>
            </form>
          )}

          {photosError ? (
            <div role="alert" className="error-msg">
              Photos could not be loaded: {photosError}{' '}
              <button type="button" className="btn sm" onClick={() => loadPhotos(selectedAlbumId)}>Try Again</button>
            </div>
          ) : photos.length === 0 ? (
            <EmptyState>No photos in this album yet.</EmptyState>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: '.75rem' }}>
              {photosPg.pageItems.map((p) => {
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
                      👍 {p.likes_count || 0} · {photoStatus(p)}
                      {p.expires_at ? ` · Stops ${formatDate(p.expires_at)}` : ''}
                    </div>
                    <div className="actions" style={{ marginTop: 'auto', flexWrap: 'wrap' }}>
                      {!isCover && (
                        <button type="button" className="btn sm" aria-label={`Set Cover: ${p.title || 'photo'}`} onClick={() => setAlbumCover(p.id)}>
                          Set Cover
                        </button>
                      )}
                      <button type="button" className="btn sm" aria-label={`Copy for Blog: ${p.title || 'photo'}`} onClick={() => copyMarkdown(p)}>
                        Copy for Blog
                      </button>
                      <button type="button" className="btn sm" aria-label={`Edit photo ${p.title || p.id}`} onClick={() => setEditingPhoto({ ...photoToForm(p), original: p })}>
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
          <Pagination
            page={photosPg.page} totalPages={photosPg.totalPages} totalItems={photosPg.totalItems} pageSize={photosPg.pageSize}
            onPageChange={photosPg.setPage} onPageSizeChange={photosPg.setPageSize}
          />
        </div>
      )}
      {confirmDialog}
    </section>
  );
}
