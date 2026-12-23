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

export default function PhotoEditForm({ editor, busy, savePhotoEdit }) {
  const { editingPhoto, setEditingPhoto, photoHeadingRef, photoError } = editor;
  return (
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
  );
}
