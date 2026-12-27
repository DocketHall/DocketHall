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
import FilterChips from '../../core/FilterChips.jsx';
import { rowsFor } from '../../core/filterChoices.js';
import type { FilterChoice } from '../../core/filterChoices.js';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { SERVICE_CATEGORIES, categoryOf } from './tabs.js';
import type { SelectTab, ServiceCard } from '../types.js';

function ServiceTile({ t, selectTab }: { t: ServiceCard; selectTab: SelectTab }) {
  return (
    <div
      className="card service-tile stack flush-bottom clickable"
    >
      <div>
        <div className="icon-row gap-below-sm">
          <ServiceIcon id={t.icon || t.id} size={20} badge />
          <h3 className="card-title">
            <button
              type="button"
              className="link-btn stretched-card-trigger"
              onClick={() => selectTab(t.id)}
            >
              {t.label}
            </button>
          </h3>
        </div>
        <p className="muted small-text flush-top flush-bottom">
          {t.description}
        </p>
      </div>
      <div className="card-actions text-accent small-strong" aria-hidden="true">
        {t.actionLabel}
      </div>
    </div>
  );
}

export default function ServiceDirectory({ visibleTabs, serviceCategory, setServiceCategory, selectTab }: {
  visibleTabs: ServiceCard[];
  serviceCategory: string;
  setServiceCategory: (category: string) => void;
  selectTab: SelectTab;
}) {
  const choices: FilterChoice<ServiceCard>[] = SERVICE_CATEGORIES.map(({ id, label }) => ({
    id,
    label: id === 'services' && !visibleTabs.some((v) => v.id === 'reserve') ? 'Permits & Services' : label,
    test: id === 'all' ? undefined : (t) => categoryOf(t) === id,
  }));
  return (
    <>
      <div className="between section-band wraps">
        <h2 className="card-title">City Services</h2>
        <FilterChips
          label="Filter city services by category"
          className="category-chip-bar flush-bottom"
          choices={choices}
          value={serviceCategory}
          onChange={setServiceCategory}
        />
      </div>
      <div
        className="card-grid"
      >
        {rowsFor(visibleTabs, choices, serviceCategory).map((t) => (
          <ServiceTile key={t.id} t={t} selectTab={selectTab} />
        ))}
      </div>
    </>
  );
}
