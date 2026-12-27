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
import type { GalleryPicker } from '../componentTypes.js';
import ModalDialog from '../ModalDialog.jsx';
import CloseDialogButton from '../CloseDialogButton.jsx';
import GalleryGrid from './GalleryGrid.jsx';
import QuickUploadForm from './QuickUploadForm.jsx';
import LiveStatus from '../LiveStatus.jsx';

interface PhotoPickerDialogProps {
  fieldId: string;
  picker: GalleryPicker;
  insertImageMarkdown: (url: string, alt?: string, caption?: string) => void;
  onUseUrl: () => void;
}

export default function PhotoPickerDialog({ fieldId, picker, insertImageMarkdown, onUseUrl }: PhotoPickerDialogProps) {
  const {
    setPickerOpen, pickerLoading, galleryPhotos, galleryAlbums, galleryQuery, setGalleryQuery, galleryUnavailable,
  } = picker;
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Insert Photo from Gallery" onClose={() => setPickerOpen(false)}>
      <div className="modal-card md">
        <div className="between gap-below">
          <h2 className="card-title">Insert Picture</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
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
            <div className="field gap-below">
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
