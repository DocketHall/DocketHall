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
import type { PublicBranding, SelectTab, ServiceCard } from '../types.js';

const BUTTONS = [
  { id: 'pay', order: 20, label: 'Pay a Bill', primary: false },
  ...PUBLIC_TABS.flatMap(({ id, hero }) => (hero ? [{ primary: false, ...hero, id }] : [])),
].sort((a, b) => a.order - b.order);

export default function StoreHero({ branding, canEditHomeText, onEditText, selectTab, visibleTabs }: {
  branding: PublicBranding;
  canEditHomeText: boolean;
  onEditText: () => void;
  selectTab: SelectTab;
  visibleTabs: ServiceCard[];
}) {
  return (
    <div className="card flush-bottom">
      <div className="between label-line">
        <h1 className="flush">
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
        <div className="column-narrow gap-below">
          <RichTextContent text={branding.home_intro_body} />
        </div>
      ) : (
        <p className="muted column-narrow lead-text">
          Find city services, meeting agendas, City Code, permits, and online payments in one place — no account required for public information.
        </p>
      )}
      <div className="gap-below column-narrow">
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
