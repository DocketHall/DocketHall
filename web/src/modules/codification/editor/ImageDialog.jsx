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

export default function ImageDialog({ image }) {
  const {
    imgModalOpen, setImgModalOpen, setImgFile, imgUrlInput, setImgUrlInput, imgAlt, setImgAlt,
    imgCaption, setImgCaption, imgBusy, imgErr, handleUploadImage, insertFromUrl,
  } = image;
  if (!imgModalOpen) return null;
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Image into City Code" onClose={() => setImgModalOpen(false)}>
      <div className="modal-card" style={{ maxWidth: 520, width: '94vw' }}>
        <div className="between" style={{ marginBottom: '.65rem' }}>
          <h2 style={{ margin: 0 }}>Insert Image / Diagram</h2>
          <button type="button" className="btn sm" onClick={() => setImgModalOpen(false)}>Close</button>
        </div>
        <div className="field" style={{ marginBottom: '.65rem' }}>
          <label htmlFor="code-img-alt">Alternative (Alt) Text (required)</label>
          <input aria-required="true"
            id="code-img-alt"
            placeholder="Describe the diagram, map, or table for screen readers..."
            value={imgAlt}
            onChange={(e) => setImgAlt(e.target.value)}
          />
        </div>
        <div className="field" style={{ marginBottom: '.75rem' }}>
          <label htmlFor="code-img-caption">Caption (optional)</label>
          <input
            id="code-img-caption"
            placeholder="e.g. Figure 1: R-1 Residential Setback Diagram"
            value={imgCaption}
            onChange={(e) => setImgCaption(e.target.value)}
          />
        </div>
        <div style={{ padding: '.75rem', background: 'var(--cd-slate-50)', borderRadius: 6, border: '1px solid var(--cd-slate-200)', marginBottom: '.75rem' }}>
          <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.9rem' }}>Upload Image File (PNG, JPEG, GIF, WEBP)</strong>
          <div className="row" style={{ alignItems: 'center' }}>
            <input
              aria-label="Upload image file"
              type="file"
              accept="image/png,image/jpeg,image/gif,image/webp"
              style={{ flex: 1, width: 'auto' }}
              onChange={(e) => setImgFile(e.target.files?.[0] || null)}
            />
            <BusyButton type="button" className="btn sm primary" busy={imgBusy} onClick={handleUploadImage}>
              {imgBusy ? 'Uploading…' : 'Upload & Insert'}
            </BusyButton>
          </div>
        </div>
        <div style={{ padding: '.75rem', background: 'var(--cd-slate-50)', borderRadius: 6, border: '1px solid var(--cd-slate-200)' }}>
          <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.9rem' }}>Or Use an Image Already on This Site</strong>
          <div className="row" style={{ alignItems: 'center' }}>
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
        {imgErr && <div className="error-msg" role="alert" style={{ marginTop: '.5rem' }}>{imgErr}</div>}
      </div>
    </ModalDialog>
  );
}
