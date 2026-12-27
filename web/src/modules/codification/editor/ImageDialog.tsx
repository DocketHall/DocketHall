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
import BusyButton from '../../../core/BusyButton.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import type { ImageInsert } from './useImageInsert.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

export default function ImageDialog({ image }: { image: ImageInsert }) {
  const {
    imgModalOpen, setImgModalOpen, setImgFile, imgUrlInput, setImgUrlInput, imgAlt, setImgAlt,
    imgCaption, setImgCaption, imgBusy, imgErr, handleUploadImage, insertFromUrl,
  } = image;
  if (!imgModalOpen) return null;
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Image into City Code" onClose={() => setImgModalOpen(false)}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="flush">Insert Image / Diagram</h2>
          <button type="button" className="btn sm" onClick={() => setImgModalOpen(false)}>Close</button>
        </div>
        <div className="field gap-below">
          <label htmlFor="code-img-alt">Alternative (Alt) Text (required)</label>
          <input aria-required="true"
            id="code-img-alt"
            placeholder="Describe the diagram, map, or table for screen readers..."
            value={imgAlt}
            onChange={(e) => setImgAlt(e.target.value)}
          />
        </div>
        <div className="field gap-below">
          <label htmlFor="code-img-caption">Caption (optional)</label>
          <input
            id="code-img-caption"
            placeholder="e.g. Figure 1: R-1 Residential Setback Diagram"
            value={imgCaption}
            onChange={(e) => setImgCaption(e.target.value)}
          />
        </div>
        <div className="box-pad surface gap-below">
          <strong className="option-title">Upload Image File (PNG, JPEG, GIF, WEBP)</strong>
          <div className="row">
            <input
              aria-label="Upload image file"
              type="file"
              accept={UPLOAD_TYPES.webPicture}
              className="grow"
              onChange={(e) => setImgFile(e.target.files?.[0] || null)}
            />
            <BusyButton type="button" className="btn sm primary" busy={imgBusy} onClick={handleUploadImage}>
              {imgBusy ? 'Uploading…' : 'Upload & Insert'}
            </BusyButton>
          </div>
        </div>
        <div className="box-pad surface">
          <strong className="option-title">Or Use an Image Already on This Site</strong>
          <div className="row">
            <label className="labelled-field">
              <span>Image URL</span>
              <input
                aria-label="Image URL"
                placeholder="/api/gallery/..."
                value={imgUrlInput}
                onChange={(e) => setImgUrlInput(e.target.value)}
              />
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
        {imgErr && <div className="error-msg gap-above-sm" role="alert">{imgErr}</div>}
      </div>
    </ModalDialog>
  );
}
