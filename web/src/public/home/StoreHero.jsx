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

export default function StoreHero({ branding, canEditHomeText, onEditText, selectTab, visibleTabs }) {
  return (
    <div className="store-hero">
      <div className="between u-gap-0p5rem u-margin-bottom-0p5rem">
        <h1 className="u-margin-0">
          {branding.home_heading || (branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub')}
        </h1>
        {canEditHomeText && (
          <button
            type="button"
            className="btn sm"
            onClick={onEditText}
          >
            Edit Page Text
          </button>
        )}
      </div>
      {branding.home_intro_body ? (
        <div className="u-max-width-65ch u-margin-bottom-1p1rem">
          <RichTextContent text={branding.home_intro_body} />
        </div>
      ) : (
        <p className="muted u-margin-0-0-1p1rem u-max-width-65ch u-font-size-1p02rem">
          Find city services, meeting agendas, City Code, permits, and online payments in one place — no account required for public information.
        </p>
      )}
      <div className="u-max-width-640px u-margin-bottom-1rem">
        <GlobalSearchBar onSelectTab={selectTab} />
      </div>
      <div className="actions" role="group" aria-label="Popular resident actions">
        {[
          { id: 'permits', label: 'Apply for a Permit', primary: true },
          { id: 'pay', label: 'Pay a Bill' },
          { id: 'complaints', label: 'Report an Issue' },
          { id: 'agendas', label: 'View Agendas' },
          { id: 'codification', label: 'City Code' },
        ]
          .filter((item) => visibleTabs.some((t) => t.id === item.id || (item.id === 'pay' && ['utilities', 'citations'].includes(t.id))))
          .map((item) => (
            <button
              key={item.id}
              type="button"
              className={`btn pill${item.primary ? ' primary' : ''}`}
              onClick={() => selectTab(item.id)}
            >
              {item.label}
            </button>
          ))}
      </div>
    </div>
  );
}
