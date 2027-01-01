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

import React, { useState } from 'react';
import { api } from '../../../core/api.js';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import ModalDialog from '../../../core/ModalDialog.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import FileInput from '../../../core/FileInput.jsx';
import { sameSiteImageSrc } from '../../../core/safeUrl.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { SectionImageOut } from '../../../core/apiTypes/index.js';

const noDescription = () => validationError([{ loc: ['body', 'alt'], msg: 'Alternative (Alt) Text is required for accessibility.' }]);

interface ImageDialogProps {
  sectionId: number;
  onInsert: (url: string, alt: string, caption: string) => void;
  onClose: () => void;
  showToast: ShowToast;
}

/** Not a <form>: a picture is either uploaded or named, each with its own button. */
export default function ImageDialog({ sectionId, onInsert, onClose, showToast }: ImageDialogProps) {
  const [file, setFile] = useState<File | null>(null);
  const form = useAppForm({
    values: { alt: '', caption: '', url: '' },
    send: ({ alt }) => {
      if (!file) throw new Error('Select an image file (PNG, JPEG, GIF, or WEBP).');
      if (!alt.trim()) throw noDescription();
      const fd = new FormData();
      fd.append('file', file);
      return api<SectionImageOut>(`/api/codification/sections/${sectionId}/images`, { method: 'POST', body: fd });
    },
    done: ({ url }, { alt, caption }) => {
      onInsert(url, alt, caption);
      showToast('Image uploaded and inserted into section text', 'ok');
    },
  });

  const insertFromUrl = () => {
    const { alt, caption, url } = form.getValues();
    const clean = sameSiteImageSrc(url);
    if (!clean) {
      form.setError(validationError([{ loc: ['body', 'url'], msg: 'Use an image stored on this site, such as /api/gallery/public/photos/12/image. To use a picture from elsewhere, upload it above.' }]));
    } else if (!alt.trim()) {
      form.setError(noDescription());
    } else {
      onInsert(clean, alt, caption);
    }
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Image into City Code" onClose={onClose} busy={form.busy}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="flush">Insert Image / Diagram</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <Field label="Alternative (Alt) Text" className="gap-below" required>
          <input id="code-img-alt" placeholder="Describe the diagram, map, or table for screen readers..." {...form.register('alt')} />
        </Field>
        <div className="field gap-below">
          <label htmlFor="code-img-caption">Caption (optional)</label>
          <input id="code-img-caption" placeholder="e.g. Figure 1: R-1 Residential Setback Diagram" {...form.register('caption')} />
        </div>
        <div className="box-pad surface gap-below">
          <strong className="option-title">Upload Image File</strong>
          <div className="row">
            <FileInput
              aria-label="Upload image file"
              kind="web_picture"
              className="grow"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            <BusyButton type="button" className="btn sm primary" busy={form.busy} onClick={() => form.submit()}>
              {form.busy ? 'Uploading…' : 'Upload & Insert'}
            </BusyButton>
          </div>
        </div>
        <div className="box-pad surface">
          <strong className="option-title">Or Use an Image Already on This Site</strong>
          <div className="row">
            <label className="labelled-field">
              <span>Image URL</span>
              <input aria-label="Image URL" placeholder="/api/gallery/..." {...form.register('url')} />
            </label>
            <button
              type="button"
              className="btn sm"
              onClick={insertFromUrl}
            >
              Insert URL
            </button>
          </div>
        </div>
        <FormError error={form.error} />
      </div>
    </ModalDialog>
  );
}
