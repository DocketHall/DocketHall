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
import { publicData } from '../publicRequest.js';

  const SERVICE_CARDS = [
    ['agendas', 'Meeting Agendas & Minutes'],
    ['permits', 'Permits & Fees'],
    ['codification', 'City Code'],
    ['records', 'Public Records'],
    ['complaints', 'Report an Issue'],
    ['calendar', 'City Calendar'],
    ['reservations', 'Reservations & Rentals'],
    ['notices', 'News, Notices, Bids & Jobs'],
    ['blog', 'Blog & Community Updates'],
    ['directory', 'Directory, Locations & FAQs'],
    ['forms', 'Forms & Opinion Polls'],
    ['pages', 'City Info Pages & Quick Links'],
    ['utilities', 'Pay Utility Bill'],
    ['citations', 'Pay / Contest Citation'],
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
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem', marginBottom: '.35rem' }}>
      <h2 style={{ margin: 0, fontSize: '.95rem' }}>Public Home Page Service Cards</h2>
      <div style={{ display: 'flex', gap: '.4rem' }}>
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
    <p className="muted" style={{ marginTop: 0, fontSize: '.85rem' }}>
      Choose which service cards and tabs are visible on the public home page. Unchecking a card hides it from residents while keeping staff tools active.
    </p>
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '.45rem .85rem', marginBottom: '1rem' }}>
      {cards.map(([id, label]) => {
        const isVisible = !form.home_hidden_cards.includes(id);
        return (
          <label key={id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.45rem', cursor: 'pointer', fontSize: '.88rem' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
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
