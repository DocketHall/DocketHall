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

import React from 'react';
import { api } from '../api.js';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import BusyButton from '../BusyButton.jsx';
import FileInput from '../FileInput.jsx';
import { useAppForm } from '../form.js';
import type { GalleryAlbumOut, GalleryPhotoOut } from '../apiTypes/index.js';

interface QuickUploadFormProps {
  fieldId: string;
  albums: GalleryAlbumOut[];
  onUploaded: (photo: GalleryPhotoOut) => void;
}

export default function QuickUploadForm({ fieldId, albums, onUploaded }: QuickUploadFormProps) {
  const form = useAppForm({
    values: { album: String(albums[0].id), file: null as File | null, alt_text: '' },
    send: async ({ album, file, alt_text }) => {
      if (!album || !file) throw new Error('Select an album and an image file.');
      const alt = alt_text.trim();
      if (!alt) throw new Error('Alternative (Alt) Text is required.');
      const body = new FormData();
      body.append('file', file);
      body.append('alt_text', alt);
      body.append('title', alt.slice(0, 60));
      return api<GalleryPhotoOut>(`/api/gallery/albums/${album}/photos`, { method: 'POST', body });
    },
    done: (photo) => { if (photo?.image_url) onUploaded(photo); },
  });
  return (
    <Form of={form} fields={{ file: `${fieldId}-gal-file` }} className="surface box-pad">
      <strong className="option-title">Or Upload a New Photo to Gallery</strong>
      <div className="row">
        <div className="field grow">
          <label htmlFor={`${fieldId}-gal-alb`}>Album</label>
          <select id={`${fieldId}-gal-alb`} {...form.register('album')}>
            {albums.map((a) => (
              <option key={a.id} value={String(a.id)}>{a.title}</option>
            ))}
          </select>
        </div>
        <div className="field grow">
          <label htmlFor={`${fieldId}-gal-file`}>Image File</label>
          <FileInput
            id={`${fieldId}-gal-file`}
            kind="web_picture"
            onChange={(e) => form.set('file', e.target.files?.[0] || null)}
          />
        </div>
      </div>
      <Field label="Alternative (Alt) Text" required>
        <input id={`${fieldId}-gal-alt`}
          placeholder="Describe the picture for screen readers..."
          {...form.register('alt_text')}
        />
      </Field>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
        {form.busy ? 'Uploading…' : 'Upload & Insert'}
      </BusyButton>
    </Form>
  );
}
