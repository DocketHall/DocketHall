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

export default function PhotoUploadForm({ editor, uploadError, busy, uploadPhoto }) {
  const { setPhotoFile, photoInputKey, photoForm, setPhotoForm } = editor;
  return (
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
  );
}
