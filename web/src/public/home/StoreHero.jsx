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
import { PUBLIC_TABS } from '../../core/siteParts.js';
import { GlobalSearchBar } from '../PublicHomeWidgets.jsx';

const BUTTONS = [
  { id: 'pay', order: 20, label: 'Pay a Bill', primary: false },
  ...PUBLIC_TABS.flatMap(({ id, hero }) => (hero ? [{ primary: false, ...hero, id }] : [])),
].sort((a, b) => a.order - b.order);

export default function StoreHero({ branding, canEditHomeText, onEditText, selectTab, visibleTabs }) {
  return (
    <div className="store-hero">
      <div className="between" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
        <h1 style={{ margin: 0 }}>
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
        <div style={{ maxWidth: '65ch', marginBottom: '1.1rem' }}>
          <RichTextContent text={branding.home_intro_body} />
        </div>
      ) : (
        <p className="muted" style={{ margin: '0 0 1.1rem', maxWidth: '65ch', fontSize: '1.02rem' }}>
          Find city services, meeting agendas, City Code, permits, and online payments in one place — no account required for public information.
        </p>
      )}
      <div style={{ maxWidth: 640, marginBottom: '1rem' }}>
        <GlobalSearchBar onSelectTab={selectTab} />
      </div>
      <div className="actions" role="group" aria-label="Popular resident actions">
        {BUTTONS
          .filter((item) => visibleTabs.some((t) => (item.id === 'pay' ? t.paysBills : t.id === item.id)))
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
