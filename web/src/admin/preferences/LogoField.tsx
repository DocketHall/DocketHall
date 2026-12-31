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
import LiveStatus from '../../core/LiveStatus.jsx';
import type { BrandingImages } from './useBrandingImages.js';
import FileInput from '../../core/FileInput.jsx';
import { useFileCheck } from '../../core/uploadKinds.js';

export default function LogoField({ images }: { images: BrandingImages }) {
  const { hasLogo, logoVersion, logoLoadErr, setLogoLoadErr, uploadLogoFile, handleRemoveLogo } = images;
  const fitFiles = useFileCheck('city_logo');
  const [dragOver, setDragOver] = useState(false);
  return (
  <div className="stack-md ruled gap-below">
    <div>
      <h2 className="block-title">City Logo</h2>
      <p className="muted small-text flush">Prints on the public portal header, Agenda packets, and Permit PDFs.</p>
    </div>
    <div className="field">
      <label htmlFor="pref-logo-file">City Logo (prints on first page &amp; page header)</label>
    <div className="cluster-tight">
      {hasLogo && !logoLoadErr && (
        <img
          id="pref-logo-preview"
          alt="City Logo"
          src={`/api/branding/logo?v=${logoVersion}`}
          onError={() => setLogoLoadErr(true)}
          className="panel adm-image-preview"
        />
      )}
      <LiveStatus className="muted small-text">
        {hasLogo && logoLoadErr && 'Logo image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <FileInput
        id="pref-logo-file"
        kind="city_logo"
        onChange={async (e) => {
          const f = e.target.files?.[0];
          await uploadLogoFile(f);
          e.target.value = '';
        }}
      />
      {hasLogo && (
        <button type="button" id="pref-logo-remove" className="btn sm danger" onClick={handleRemoveLogo}>
          Remove Logo
        </button>
      )}
    </div>
    <div
      id="pref-logo-drop"
      className={`drop-zone${dragOver ? ' drag-over' : ''} gap-above`}
      onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
      onDragLeave={() => setDragOver(false)}
      onDrop={async (e) => {
        e.preventDefault();
        setDragOver(false);
        const [f] = fitFiles(e.dataTransfer?.files);
        if (f) await uploadLogoFile(f);
      }}
    >
      Drag &amp; drop a city logo image here
    </div>
  </div>
  </div>
  );
}
