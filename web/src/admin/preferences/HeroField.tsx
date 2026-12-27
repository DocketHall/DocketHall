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
import type { BrandingImages } from './useBrandingImages.js';
import { UPLOAD_TYPES } from '../../core/uploadTypes.js';

export default function HeroField({ images }: { images: BrandingImages }) {
  const { hasHero, heroVer, heroLoadErr, setHeroLoadErr, uploadHeroFile, handleRemoveHero } = images;
  return (
  <div className="field gap-below">
    <label htmlFor="pref-hero-file">Public Portal Hero Banner Image (full-bleed welcome banner)</label>
    <div className="cluster-tight">
      {hasHero && !heroLoadErr && (
        <img
          id="pref-hero-preview"
          alt="Public Portal Hero Banner"
          src={`/api/branding/hero?t=${heroVer}`}
          onError={() => setHeroLoadErr(true)}
          className="panel adm-image-preview"
        />
      )}
      <LiveStatus className="muted small-text">
        {hasHero && heroLoadErr && 'Hero banner image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <input
        id="pref-hero-file"
        type="file"
        accept={UPLOAD_TYPES.cityPicture}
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
    <div className="muted help-text">
      Recommended: wide landscape image (1600×500px or larger, WebP/JPEG/PNG, up to 10 MB).
    </div>
  </div>
  );
}
