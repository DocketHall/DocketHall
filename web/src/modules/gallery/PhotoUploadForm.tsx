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
import { UPLOAD_TYPES } from '../../core/uploadTypes.js';

interface PhotoUploadFormProps {
  editor: PhotoEditor;
  uploadError: unknown;
  busy: boolean;
  uploadPhoto: (e: FormEvent) => void;
}

export default function PhotoUploadForm({ editor, uploadError, busy, uploadPhoto }: PhotoUploadFormProps) {
  const { setPhotoFile, photoInputKey, photoForm, setPhotoForm } = editor;
  return (
    <form onSubmit={uploadPhoto} className="surface gap-below boxed-pad">
      <FormError error={uploadError} fields={{ title: 'gal-photo-title', alt_text: 'gal-photo-alt', caption: 'gal-photo-caption', credit: 'gal-photo-credit', publish_at: 'gal-photo-start', expires_at: 'gal-photo-stop', file: 'gal-photo-file' }} />
      <h3 className="panel-title">Upload Picture</h3>
      <div className="row">
        <div className="field field-lg">
          <label htmlFor="gal-photo-file">Image File (PNG, JPEG, GIF, WebP) *</label>
          <input aria-required="true"
            key={photoInputKey}
            id="gal-photo-file"
            type="file"
            accept={UPLOAD_TYPES.webPicture}
            onChange={(e) => setPhotoFile(e.target.files?.[0] || null)}
          />
        </div>
        <div className="field field-md">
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
        <div className="field field-main">
          <label htmlFor="gal-photo-caption">Caption (optional)</label>
          <input
            id="gal-photo-caption"
            placeholder="Displayed below the photo in slideshow view"
            value={photoForm.caption}
            onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, caption: value })); }}
          />
        </div>
        <div className="field field-sm">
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
        <div className="field field-md">
          <label htmlFor="gal-photo-start">Start Display Date/Time</label>
          <input
            id="gal-photo-start"
            type="datetime-local"
            value={photoForm.publish_at}
            onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, publish_at: value })); }}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="gal-photo-stop">Stop Display Date (optional)</label>
          <input
            id="gal-photo-stop"
            type="date"
            value={photoForm.expires_at}
            onChange={(e) => { const { value } = e.target; setPhotoForm((f) => ({ ...f, expires_at: value })); }}
          />
        </div>
      </div>
      <div className="cluster-section">
        <label className="icon-label">
          <input
            type="checkbox"
            checked={photoForm.is_published}
            onChange={(e) => { const { checked } = e.target; setPhotoForm((f) => ({ ...f, is_published: checked })); }}
          />
          Published
        </label>
        <label className="icon-label">
          <input
            type="checkbox"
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
  );
}
