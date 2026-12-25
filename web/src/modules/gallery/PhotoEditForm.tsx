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

import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import type { FormEvent } from 'react';
import type { PhotoEditor } from './useGalleryState.js';

interface PhotoEditFormProps {
  /** The form is drawn only while a photo is being edited. */
  editor: PhotoEditor;
  busy: boolean;
  savePhotoEdit: (e: FormEvent) => void;
}

export default function PhotoEditForm({ editor, busy, savePhotoEdit }: PhotoEditFormProps) {
  const { setEditingPhoto, photoHeadingRef, photoError } = editor;
  // AlbumPhotos draws this form only while there is one.
  const editingPhoto = editor.editingPhoto!;
  return (
    <form onSubmit={savePhotoEdit} className="box-info gap-below boxed-pad">
      <FormError error={photoError} fields={{ title: 'edit-photo-title', credit: 'edit-photo-credit', alt_text: 'edit-photo-alt', caption: 'edit-photo-caption', publish_at: 'edit-photo-start', expires_at: 'edit-photo-stop' }} />
      <h3 ref={photoHeadingRef} tabIndex={-1} className="panel-title">Edit Photo: {editingPhoto.title}</h3>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="edit-photo-title">Photo Name</label>
          <input
            id="edit-photo-title"
            value={editingPhoto.title}
            onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p!, title: value })); }}
          />
        </div>
        <div className="field field-grow">
          <label htmlFor="edit-photo-credit">Credit</label>
          <input
            id="edit-photo-credit"
            value={editingPhoto.credit}
            onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p!, credit: value })); }}
          />
        </div>
      </div>
      <div className="field">
        <label htmlFor="edit-photo-alt">Alt Text (required)</label>
        <input
          id="edit-photo-alt"
          required
          value={editingPhoto.alt_text}
          onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p!, alt_text: value })); }}
        />
      </div>
      <div className="row">
        <div className="field field-wide">
          <label htmlFor="edit-photo-caption">Caption</label>
          <input
            id="edit-photo-caption"
            value={editingPhoto.caption}
            onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p!, caption: value })); }}
          />
        </div>
        <div className="field">
          <label htmlFor="edit-photo-start">Start Display Date/Time</label>
          <input
            id="edit-photo-start"
            type="datetime-local"
            value={editingPhoto.publish_at}
            onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p!, publish_at: value })); }}
          />
        </div>
        <div className="field">
          <label htmlFor="edit-photo-stop">Stop Display Date</label>
          <input
            id="edit-photo-stop"
            type="date"
            value={editingPhoto.expires_at || ''}
            onChange={(e) => { const { value } = e.target; setEditingPhoto((p) => ({ ...p!, expires_at: value })); }}
          />
        </div>
      </div>
      <label className="check-label gap-below">
        <input
          type="checkbox"
          checked={editingPhoto.is_published}
          onChange={(e) => { const { checked } = e.target; setEditingPhoto((p) => ({ ...p!, is_published: checked })); }}
        />
        Show This Photo to the Public
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Photo</BusyButton>
        <button type="button" className="btn sm" onClick={() => setEditingPhoto(null)}>Cancel</button>
      </div>
    </form>
  );
}
