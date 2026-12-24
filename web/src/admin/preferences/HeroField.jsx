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
import LiveStatus from '../../core/LiveStatus.jsx';

export default function HeroField({ images }) {
  const { hasHero, heroVer, heroLoadErr, setHeroLoadErr, uploadHeroFile, handleRemoveHero } = images;
  return (
  <div className="field" style={{ marginBottom: '1.1rem' }}>
    <label htmlFor="pref-hero-file">Public Portal Hero Banner Image (full-bleed welcome banner)</label>
    <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
      {hasHero && !heroLoadErr && (
        <img
          id="pref-hero-preview"
          alt="Public Portal Hero Banner"
          src={`/api/branding/hero?t=${heroVer}`}
          onError={() => setHeroLoadErr(true)}
          style={{ maxHeight: '90px', maxWidth: '280px', objectFit: 'cover', border: '1px solid var(--cd-steel-line-strong)', borderRadius: '6px' }}
        />
      )}
      <LiveStatus className="muted" style={{ fontSize: '.84rem' }}>
        {hasHero && heroLoadErr && 'Hero banner image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <input
        id="pref-hero-file"
        type="file"
        accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
        style={{ width: 'auto' }}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          await uploadHeroFile(f);
          e.target.value = '';
        }}
      />
      {hasHero && (
        <button type="button" id="pref-hero-remove" className="btn sm danger" onClick={handleRemoveHero}>
          Remove Banner
        </button>
      )}
    </div>
    <div className="muted" style={{ fontSize: '.78rem', marginTop: '.25rem' }}>
      Recommended: wide landscape image (1600×500px or larger, WebP/JPEG/PNG, up to 10 MB).
    </div>
  </div>
  );
}
