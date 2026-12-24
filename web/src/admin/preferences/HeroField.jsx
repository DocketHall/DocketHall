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
  <div className="field u-mb-100">
    <label htmlFor="pref-hero-file">Public Portal Hero Banner Image (full-bleed welcome banner)</label>
    <div className="u-display-flex u-items-center u-gap-75 u-wrap-wrap">
      {hasHero && !heroLoadErr && (
        <img
          id="pref-hero-preview"
          alt="Public Portal Hero Banner"
          src={`/api/branding/hero?t=${heroVer}`}
          onError={() => setHeroLoadErr(true)}
          className="u-maxh-90px u-maxw-280px u-object-fit-cover u-border-1px-solid-steel-line-strong u-radius-6px"
        />
      )}
      <LiveStatus className="muted u-fs-85">
        {hasHero && heroLoadErr && 'Hero banner image unavailable — upload a replacement or remove.'}
      </LiveStatus>
      <input
        id="pref-hero-file"
        type="file"
        accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
        className="u-w-auto"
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
    <div className="muted u-fs-80 u-mt-25">
      Recommended: wide landscape image (1600×500px or larger, WebP/JPEG/PNG, up to 10 MB).
    </div>
  </div>
  );
}
