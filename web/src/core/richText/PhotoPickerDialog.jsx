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
import ModalDialog from '../ModalDialog.jsx';
import GalleryGrid from './GalleryGrid.jsx';
import QuickUploadForm from './QuickUploadForm.jsx';
import LiveStatus from '../LiveStatus.jsx';

export default function PhotoPickerDialog({ fieldId, picker, insertImageMarkdown, onUseUrl }) {
  const {
    setPickerOpen, pickerLoading, galleryPhotos, galleryAlbums, galleryQuery, setGalleryQuery, galleryUnavailable,
  } = picker;
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Photo from Gallery" onClose={() => setPickerOpen(false)}>
      <div className="modal-card" style={{ maxWidth: 680, width: '94vw', maxHeight: '85vh', overflowY: 'auto' }}>
        <div className="between" style={{ marginBottom: '.65rem' }}>
          <h2 style={{ margin: 0, fontSize: '1.17rem' }}>Insert Picture</h2>
          <button type="button" className="btn sm" onClick={() => setPickerOpen(false)}>Close</button>
        </div>

        {galleryUnavailable ? (
          <div>
            <p className="muted">Photo Gallery module is not enabled or accessible. You can still insert an image by URL:</p>
            <button
              type="button"
              className="btn primary"
              onClick={() => {
                setPickerOpen(false);
                onUseUrl();
              }}
            >
              Insert Image URL
            </button>
          </div>
        ) : (
          <>
            <div className="field" style={{ marginBottom: '.65rem' }}>
              <label htmlFor={`${fieldId}-gal-search`}>Search Photo Gallery</label>
              <input
                id={`${fieldId}-gal-search`}
                placeholder="Filter by title, alt text, or album..."
                value={galleryQuery}
                onChange={(e) => setGalleryQuery(e.target.value)}
              />
            </div>

            {pickerLoading ? (
              <LiveStatus className="muted">Loading gallery photos…</LiveStatus>
            ) : (
              <GalleryGrid
                photos={galleryPhotos}
                query={galleryQuery}
                onPick={(p) => {
                  insertImageMarkdown(p.image_url, p.alt_text, p.caption);
                  setPickerOpen(false);
                }}
              />
            )}

            {galleryAlbums.length > 0 && <QuickUploadForm fieldId={fieldId} picker={picker} />}
          </>
        )}
      </div>
    </ModalDialog>
  );
}
