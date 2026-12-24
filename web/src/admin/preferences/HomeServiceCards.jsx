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

import React, { useEffect, useState } from 'react';
import { publicData } from '../../core/publicRequest.js';
import { PUBLIC_TABS } from '../../core/siteParts.js';

const SERVICE_CARDS = [
  ...PUBLIC_TABS.map((tab) => [tab.card || tab.id, tab.label]),
  ['transparency', 'City Transparency Snapshot & Performance Dashboard'],
];

/** Which service cards and tabs the public home page shows. */
export default function HomeServiceCards({ form, setForm, setField }) {
  const [pages, setPages] = useState([]);
  useEffect(() => {
    // Only what modules add; the cards above are always listed.
    publicData('/api/modules/public', null)
      .then((d) => setPages((d?.pages || []).map((page) => [page.id, page.label])))
      .catch(() => {});
  }, []);
  const cards = [...SERVICE_CARDS, ...pages];
  return (
    <>
    <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-50 u-mb-35">
      <h2 className="u-m-0 u-fs-95">Public Home Page Service Cards</h2>
      <div className="u-display-flex u-gap-40">
        <button
          type="button"
          className="btn sm"
          onClick={() => setField('home_hidden_cards', [])}
        >
          Check All
        </button>
        <button
          type="button"
          className="btn sm"
          onClick={() => setField('home_hidden_cards', cards.map(([id]) => id))}
        >
          Uncheck All
        </button>
      </div>
    </div>
    <p className="muted u-mt-0 u-fs-85">
      Choose which service cards and tabs are visible on the public home page. Unchecking a card hides it from residents while keeping staff tools active.
    </p>
    <div className="u-display-grid u-cols-repeat-auto-fill-minmax-220px-1fr u-gap-p45rem-p85rem u-mb-100">
      {cards.map(([id, label]) => {
        const isVisible = !form.home_hidden_cards.includes(id);
        return (
          <label key={id} className="u-display-inline-flex u-items-center u-gap-45 u-cursor-pointer u-fs-88">
            <input
              type="checkbox"
              className="u-w-auto u-shrink-0"
              checked={isVisible}
              onChange={(e) => {
                const checked = e.target.checked;
                setForm((prev) => {
                  const others = prev.home_hidden_cards.filter((c) => c !== id);
                  return { ...prev, home_hidden_cards: checked ? others : [...others, id] };
                });
              }}
            />
            <span>{label}</span>
          </label>
        );
      })}
    </div>
    </>
  );
}
