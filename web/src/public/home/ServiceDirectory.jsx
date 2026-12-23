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
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { SERVICE_CATEGORIES, SERVICE_CATEGORY_MAP } from './tabs.js';

function ServiceTile({ t, selectTab }) {
  return (
    <div
      className="card service-tile u-cursor-pointer u-display-flex u-flex-direction-column u-justify-content-space-between u-gap-0p75rem u-margin-bottom-0"
    >
      <div>
        <div className="u-display-flex u-align-items-center u-gap-0p65rem u-margin-bottom-0p45rem">
          <ServiceIcon id={t.id} size={20} badge />
          <h3 className="u-margin-0 u-font-size-1p1rem">
            <button
              type="button"
              className="link-btn stretched-card-trigger u-color-inherit u-font-weight-inherit u-font-size-inherit u-text-decoration-none"
              onClick={() => selectTab(t.id)}
            >
              {t.label}
            </button>
          </h3>
        </div>
        <p className="muted u-margin-0 u-font-size-0p92rem u-line-height-1p45">
          {t.description}
        </p>
      </div>
      <div className="u-font-size-0p9rem u-font-weight-600 u-color-primary" aria-hidden="true">
        {t.actionLabel}
      </div>
    </div>
  );
}

export default function ServiceDirectory({ visibleTabs, serviceCategory, setServiceCategory, selectTab }) {
  return (
    <>
      <div className="between section-band u-gap-0p5rem u-flex-wrap-wrap">
        <h2 className="u-margin-0 u-font-size-1p15rem">City Services</h2>
        <div className="category-chip-bar u-margin-bottom-0" role="group" aria-label="Filter city services by category">
          {SERVICE_CATEGORIES.map((cat) => (
            <button
              key={cat.id}
              type="button"
              className={`category-chip${serviceCategory === cat.id ? ' active' : ''}`}
              aria-pressed={serviceCategory === cat.id}
              onClick={() => setServiceCategory(cat.id)}
            >
              <span>{cat.id === 'services' && !visibleTabs.some((v) => v.id === 'reserve') ? 'Permits & Services' : cat.label}</span>
            </button>
          ))}
        </div>
      </div>
      <div
        className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-290px-1fr u-gap-1rem"
      >
        {(serviceCategory !== 'all'
          ? visibleTabs.filter((t) => SERVICE_CATEGORY_MAP[t.id] === serviceCategory)
          : visibleTabs
        ).map((t) => (
          <ServiceTile key={t.id} t={t} selectTab={selectTab} />
        ))}
      </div>
    </>
  );
}
