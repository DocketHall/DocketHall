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
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { useState } from 'react';
import { api } from '../../core/api.js';
import { cityMoment } from '../../core/cityTime.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { GalleryPhotoOut } from '../../core/apiTypes/index.js';
import { EMPTY_PHOTO_FORM, needed } from './galleryFields.js';
import FileInput from '../../core/FileInput.jsx';

const EMPTY = { ...EMPTY_PHOTO_FORM, file: null as File | null };

export default function PhotoUploadForm({ albumId }: { albumId: number }) {
  const showToast = useToast();
  // A new file box is the only way to empty one.
  const [uploads, setUploads] = useState(0);
  const form = useAppForm({
    values: EMPTY,
    blankAfter: true,
    send: async (values) => {
      if (!values.file) throw needed('file', 'Please choose an image file to upload');
      if (!values.alt_text.trim()) throw needed('alt_text', 'Alternative (Alt) Text is required for WCAG accessibility');
      const body = new FormData();
      body.append('file', values.file);
      body.append('title', values.title.trim());
      body.append('alt_text', values.alt_text.trim());
      body.append('caption', values.caption.trim());
      body.append('credit', values.credit.trim());
      body.append('is_published', String(values.is_published));
      if (values.publish_at) body.append('publish_at', cityMoment(values.publish_at).toISOString());
      if (values.expires_at) body.append('expires_at', values.expires_at);
      body.append('set_as_cover', String(values.set_as_cover));
      await api<GalleryPhotoOut>(`/api/gallery/albums/${albumId}/photos`, { method: 'POST', body });
    },
    done: async () => {
      showToast('Photo uploaded to album', 'ok');
      setUploads((n) => n + 1);
      await refresh('/api/gallery');
    },
  });
  return (
    <Form of={form} fields={{ file: 'gal-photo-file' }} className="surface gap-below boxed-pad">
      <h3 className="panel-title">Upload Picture</h3>
      <div className="row">
        <Field label="Image File" className="field-lg" required>
          <FileInput key={uploads}
            id="gal-photo-file"
            kind="web_picture"
            onChange={(e) => form.set('file', e.target.files?.[0] || null)}
          />
        </Field>
        <div className="field field-md">
          <label htmlFor="gal-photo-title">Photo Name / Title</label>
          <input
            id="gal-photo-title"
            placeholder="e.g. Lakefront Pavilion Ribbon Cutting"
            {...form.register('title')}
          />
        </div>
      </div>
      <Field label="Alternative (Alt) Text" required>
        <input
          id="gal-photo-alt" placeholder="Describe what is visible in the photo, e.g. Mayor and residents cutting a red ribbon at the park pavilion"
          {...form.register('alt_text')}
        />
      </Field>
      <div className="row">
        <div className="field field-main">
          <label htmlFor="gal-photo-caption">Caption (optional)</label>
          <input
            id="gal-photo-caption"
            placeholder="Displayed below the photo in slideshow view"
            {...form.register('caption')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="gal-photo-credit">Photographer Credit (optional)</label>
          <input
            id="gal-photo-credit"
            placeholder="e.g. Photo by Jane Doe"
            {...form.register('credit')}
          />
        </div>
      </div>
      <div className="row">
        <div className="field field-md">
          <label htmlFor="gal-photo-start">Start Display Date/Time</label>
          <input
            id="gal-photo-start"
            type="datetime-local"
            {...form.register('publish_at')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="gal-photo-stop">Stop Display Date (optional)</label>
          <input
            id="gal-photo-stop"
            type="date"
            {...form.register('expires_at')}
          />
        </div>
      </div>
      <div className="cluster-section">
        <label className="icon-label">
          <input
            type="checkbox"
            {...form.register('is_published')}
          />
          Published
        </label>
        <label className="icon-label">
          <input
            type="checkbox"
            {...form.register('set_as_cover')}
          />
          Set as Album Cover
        </label>
      </div>
      <BusyButton type="submit" className="btn primary" busy={form.busy}>
        {form.busy ? 'Uploading…' : '+ Upload Photo'}
      </BusyButton>
    </Form>
  );
}
