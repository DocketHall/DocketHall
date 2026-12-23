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

export default function QuickUploadForm({ fieldId, picker }) {
  const {
    galleryAlbums, quickAlbumId, setQuickAlbumId, setQuickUploadFile, quickAlt, setQuickAlt, quickBusy,
    quickErr, handleQuickUpload,
  } = picker;
  return (
    <form onSubmit={handleQuickUpload} style={{ padding: '.75rem', background: '#f8fafc', borderRadius: 6, border: '1px solid #e2e8f0' }}>
      <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.9rem' }}>Or Upload a New Photo to Gallery</strong>
      <div className="row">
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`${fieldId}-gal-alb`}>Album</label>
          <select id={`${fieldId}-gal-alb`} value={quickAlbumId} onChange={(e) => setQuickAlbumId(e.target.value)}>
            {galleryAlbums.map((a) => (
              <option key={a.id} value={String(a.id)}>{a.title}</option>
            ))}
          </select>
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`${fieldId}-gal-file`}>Image File</label>
          <input
            id={`${fieldId}-gal-file`}
            type="file"
            accept="image/png,image/jpeg,image/gif,image/webp"
            onChange={(e) => setQuickUploadFile(e.target.files?.[0] || null)}
          />
        </div>
      </div>
      <div className="field">
        <label htmlFor={`${fieldId}-gal-alt`}>Alternative (Alt) Text *</label>
        <input aria-required="true"
          id={`${fieldId}-gal-alt`}
          placeholder="Describe the picture for screen readers..."
          value={quickAlt}
          onChange={(e) => setQuickAlt(e.target.value)}
        />
      </div>
      {quickErr && <div role="alert" style={{ color: '#b91c1c', fontSize: '.82rem', marginBottom: '.4rem' }}>{quickErr}</div>}
      <button type="submit" className="btn sm primary" disabled={quickBusy}>
        {quickBusy ? 'Uploading…' : 'Upload & Insert'}
      </button>
    </form>
  );
}
