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
import type { Ref } from 'react';
import { useWatch } from 'react-hook-form';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { changedFields } from '../../core/formFields.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { GalleryPhotoOut } from '../../core/apiTypes/index.js';
import { needed, photoPayload, photoToForm } from './galleryFields.js';
import type { Photo } from './types.js';

interface PhotoEditFormProps {
  photo: Photo;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
}

export default function PhotoEditForm({ photo, headingRef, onClose }: PhotoEditFormProps) {
  const showToast = useToast();
  const form = useAppForm({
    values: photoToForm(photo),
    record: photo.id,
    send: async (values) => {
      if (!values.alt_text.trim()) throw needed('alt_text', 'Alternative (Alt) Text cannot be empty');
      const changes = changedFields(photoPayload(values), photoPayload(photoToForm(photo)));
      await api<GalleryPhotoOut>(`/api/gallery/photos/${photo.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened: photo });
    },
    done: async () => {
      showToast('Photo details updated', 'ok');
      onClose();
      await refresh('/api/gallery');
    },
  });
  const title = useWatch({ control: form.control, name: 'title' });
  return (
    <Form of={form} className="box-info gap-below boxed-pad">
      <h3 ref={headingRef} tabIndex={-1} className="panel-title">Edit Photo: {title}</h3>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="edit-photo-title">Photo Name</label>
          <input
            id="edit-photo-title"
            {...form.register('title')}
          />
        </div>
        <div className="field field-grow">
          <label htmlFor="edit-photo-credit">Credit</label>
          <input
            id="edit-photo-credit"
            {...form.register('credit')}
          />
        </div>
      </div>
      <Field label="Alt Text" required>
        <input
          id="edit-photo-alt" {...form.register('alt_text')}
        />
      </Field>
      <div className="row">
        <div className="field field-wide">
          <label htmlFor="edit-photo-caption">Caption</label>
          <input
            id="edit-photo-caption"
            {...form.register('caption')}
          />
        </div>
        <div className="field">
          <label htmlFor="edit-photo-start">Start Display Date/Time</label>
          <input
            id="edit-photo-start"
            type="datetime-local"
            {...form.register('publish_at')}
          />
        </div>
        <div className="field">
          <label htmlFor="edit-photo-stop">Stop Display Date</label>
          <input
            id="edit-photo-stop"
            type="date"
            {...form.register('expires_at')}
          />
        </div>
      </div>
      <label className="check-label gap-below">
        <input
          type="checkbox"
          {...form.register('is_published')}
        />
        Show This Photo to the Public
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save Photo</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}
