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
import RichTextContent from '../../core/RichTextContent.jsx';
import { GlobalSearchBar } from '../PublicHomeWidgets.jsx';

export default function HeroBanner({ branding, canEditHomeText, onEditText, selectTab }) {
  return (
    <section
      className="hero-banner"
      aria-label="City welcome banner"
      style={{
        backgroundImage: `linear-gradient(var(--cd-scrim), var(--cd-scrim-deep)), url('/api/branding/hero')`,
      }}
    >
      <div className="hero-content">
        <h1>
          {branding.home_heading || (branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub')}
        </h1>
        <div className="hero-subtitle">
          {branding.home_intro_body ? (
            <RichTextContent text={branding.home_intro_body} />
          ) : (
            <p>Your hub for city services, public records, and community updates</p>
          )}
        </div>
        <GlobalSearchBar heroMode onSelectTab={selectTab} />
        {canEditHomeText && (
          <div style={{ marginTop: '.75rem' }}>
            <button
              type="button"
              className="btn sm"
              style={{ background: 'var(--cd-glass-solid)', color: 'var(--cd-slate-900)' }}
              onClick={onEditText}
            >
              Edit Page Text
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
