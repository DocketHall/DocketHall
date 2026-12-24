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

export default function LogoField({ images }) {
  const { hasLogo, logoVer, logoLoadErr, setLogoLoadErr, uploadLogoFile, handleRemoveLogo } = images;
  const [dragOver, setDragOver] = useState(false);
  return (
  <div className="settings-section-row">
    <div className="settings-section-meta">
      <h2 className="u-m-0-0-p25rem u-fs-100 u-fw-600 u-text-slate-900">City Logo</h2>
      <p>Prints on the public portal header, Agenda packets, and Permit PDFs.</p>
    </div>
    <div className="field u-mb-0">
      <label htmlFor="pref-logo-file">City Logo (prints on first page &amp; page header)</label>
    <div className="u-display-flex u-items-center u-gap-75 u-wrap-wrap">
      {hasLogo && !logoLoadErr && (
        <img
          id="pref-logo-preview"
          alt="City Logo"
          src={`/api/branding/logo?t=${logoVer}`}
          onError={() => setLogoLoadErr(true)}
          className="u-maxh-72px u-maxw-220px u-border-1px-solid-steel-line-strong u-radius-4px u-p-4px u-bg-white"
        />
      )}
      <LiveStatus className="muted u-fs-85">
        {hasLogo && logoLoadErr && 'Logo image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <input
        id="pref-logo-file"
        type="file"
        accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
        className="u-w-auto"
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
      className={`drop-zone${dragOver ? ' drag-over' : ''} u-mt-50`}
      onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
      onDragLeave={() => setDragOver(false)}
      onDrop={async (e) => {
        e.preventDefault();
        setDragOver(false);
        const f = e.dataTransfer?.files?.[0];
        if (f) await uploadLogoFile(f);
      }}
    >
      Drag &amp; drop a city logo image (PNG, JPG, GIF, WEBP) here
    </div>
  </div>
  </div>
  );
}
