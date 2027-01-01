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
import { useHeroImage } from './useBrandingImages.js';
import type { BrandingImageProps } from './useBrandingImages.js';
import FileInput from '../../core/FileInput.jsx';

export default function HeroField({ branding, setMsg }: BrandingImageProps) {
  const { saved, broken, setBroken, upload, remove } = useHeroImage({ branding, setMsg });
  return (
  <div className="field gap-below">
    <label htmlFor="pref-hero-file">Public Portal Hero Banner Image (full-bleed welcome banner)</label>
    <div className="cluster-tight">
      {saved && !broken && (
        <img
          id="pref-hero-preview"
          alt="Public Portal Hero Banner"
          src={`/api/branding/hero?v=${branding.data?.hero_version}`}
          onError={() => setBroken(true)}
          className="panel adm-image-preview"
        />
      )}
      <LiveStatus className="muted small-text">
        {saved && broken && 'Hero banner image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <FileInput
        id="pref-hero-file"
        kind="city_banner"
        onChange={async (e) => {
          const f = e.target.files?.[0];
          await upload(f);
          e.target.value = '';
        }}
      />
      {saved && (
        <button type="button" id="pref-hero-remove" className="btn sm danger" onClick={remove}>
          Remove Banner
        </button>
      )}
    </div>
    <div className="muted help-text">
      Recommended: wide landscape image (1600×500px or larger).
    </div>
  </div>
  );
}
