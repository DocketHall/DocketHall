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
      <h2 style={{ margin: '0 0 .25rem', fontSize: '.96rem', fontWeight: 600, color: 'var(--cd-slate-900)' }}>City Logo</h2>
      <p>Prints on the public portal header, Agenda packets, and Permit PDFs.</p>
    </div>
    <div className="field" style={{ marginBottom: 0 }}>
      <label htmlFor="pref-logo-file">City Logo (prints on first page &amp; page header)</label>
    <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
      {hasLogo && !logoLoadErr && (
        <img
          id="pref-logo-preview"
          alt="City Logo"
          src={`/api/branding/logo?t=${logoVer}`}
          onError={() => setLogoLoadErr(true)}
          style={{ maxHeight: '72px', maxWidth: '220px', border: '1px solid var(--cd-steel-line-strong)', borderRadius: '4px', padding: '4px', background: 'var(--cd-white)' }}
        />
      )}
      <LiveStatus className="muted" style={{ fontSize: '.84rem' }}>
        {hasLogo && logoLoadErr && 'Logo image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <input
        id="pref-logo-file"
        type="file"
        accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
        style={{ width: 'auto' }}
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
      className={`drop-zone${dragOver ? ' drag-over' : ''}`}
      style={{ marginTop: '.5rem' }}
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
