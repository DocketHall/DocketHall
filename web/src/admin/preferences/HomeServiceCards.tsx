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

import React, { useCallback, useState } from 'react';
import LoadError from '../../core/LoadError.jsx';
import { useLoad } from '../../core/useLoad.js';
import { publicFetch } from '../../core/publicFetch.js';
import { PUBLIC_TABS } from '../../core/siteParts.js';
import type { BrandingForm, SetField, SetForm } from './types.js';
import type { PublicModulesOut } from '../../core/apiTypes/index.js';

const SERVICE_CARDS = [
  ...PUBLIC_TABS.map((tab) => [tab.card || tab.id, tab.label]),
  ['transparency', 'City Transparency Snapshot & Performance Dashboard'],
];

interface HomeServiceCardsProps {
  form: BrandingForm;
  setForm: SetForm;
  setField: SetField;
}

/** Which service cards and tabs the public home page shows. */
export default function HomeServiceCards({ form, setForm, setField }: HomeServiceCardsProps) {
  const [pages, setPages] = useState<[string, string][]>([]);
  // Only what modules add; the cards above are always listed.
  const loadPages = useCallback(async () => {
    const d: { pages?: { id: string; label: string }[] } = await publicFetch<PublicModulesOut>('/api/modules/public');
    setPages((d.pages || []).map((page): [string, string] => [page.id, page.label]));
  }, []);
  const { loadError, reload } = useLoad(loadPages);
  const cards = [...SERVICE_CARDS, ...pages];
  return (
    <>
    {loadError && <LoadError what="The cards that modules add" onRetry={reload} />}
    <div className="cluster-between gap-below">
      <h2 className="subheading flush-top flush">Public Home Page Service Cards</h2>
      <div className="cluster">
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
    <p className="muted gap-below flush-top">
      Choose which service cards and tabs are visible on the public home page. Unchecking a card hides it from residents while keeping staff tools active.
    </p>
    <div className="card-grid gap-below">
      {cards.map(([id, label]) => {
        const isVisible = !form.home_hidden_cards.includes(id);
        return (
          <label key={id} className="check-option">
            <input
              type="checkbox"
              className="keep-size"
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
