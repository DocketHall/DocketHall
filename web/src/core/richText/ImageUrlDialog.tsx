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
import type { FormEvent } from 'react';
import ModalDialog from '../ModalDialog.jsx';
import { safeHttpUrl } from '../safeUrl.js';

/** Mounted only while open, so it starts fresh each time. */
interface ImageUrlDialogProps {
  fieldId: string;
  onInsert: (url: string, alt: string) => void;
  onClose: () => void;
}

export default function ImageUrlDialog({ fieldId, onInsert, onClose }: ImageUrlDialogProps) {
  const [imageUrlInput, setImageUrlInput] = useState('/');
  const [imageAltInput, setImageAltInput] = useState('');
  const [imageUrlErr, setImageUrlErr] = useState('');

  const handleInsertImageUrlSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cleanUrl = imageUrlInput.trim();
    const cleanAlt = imageAltInput.trim();
    if (!cleanUrl || cleanUrl === 'https://') {
      setImageUrlErr('Please enter an image URL.');
      return;
    }
    if (!cleanUrl.startsWith('/') || !safeHttpUrl(cleanUrl)) {
      // The site's security policy blocks images hosted elsewhere.
      setImageUrlErr('Use an image stored on this site (an address starting with /). To use a picture from elsewhere, upload it to the Photo Gallery first.');
      return;
    }
    if (!cleanAlt) {
      setImageUrlErr('Alternative (Alt) text is required so screen readers can describe the image.');
      return;
    }
    onClose();
    onInsert(cleanUrl, cleanAlt);
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Image by URL" onClose={() => onClose()}>
      <div className="modal-card sm">
        <div className="between gap-below">
          <h2 className="card-title">Insert Image by URL</h2>
          <button type="button" className="btn sm" onClick={() => onClose()}>Close</button>
        </div>
        <form onSubmit={handleInsertImageUrlSubmit}>
          <div className="field gap-below">
            <label htmlFor={`${fieldId}-img-url`}>Image address on this site (/...) *</label>
            <input aria-required="true"
              id={`${fieldId}-img-url`}
              type="text"
              value={imageUrlInput}
              onChange={(e) => { setImageUrlInput(e.target.value); setImageUrlErr(''); }}
              required
            />
          </div>
          <div className="field gap-below">
            <label htmlFor={`${fieldId}-img-alt`}>Alternative (Alt) Text *</label>
            <input aria-required="true"
              id={`${fieldId}-img-alt`}
              type="text"
              placeholder="Describe the image for screen readers..."
              value={imageAltInput}
              onChange={(e) => { setImageAltInput(e.target.value); setImageUrlErr(''); }}
              required
            />
          </div>
          {imageUrlErr && <div role="alert" className="error-msg gap-below-sm">{imageUrlErr}</div>}
          <div className="actions actions-end gap-above-sm">
            <button type="button" className="btn" onClick={() => onClose()}>Cancel</button>
            <button type="submit" className="btn primary">Insert Image</button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
