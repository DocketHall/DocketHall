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
import { SERVICE_CATEGORIES, categoryOf } from './tabs.js';

function ServiceTile({ t, selectTab }) {
  return (
    <div
      className="card service-tile u-cursor-pointer u-display-flex u-dir-column u-justify-space-between u-gap-75 u-mb-0"
    >
      <div>
        <div className="u-display-flex u-items-center u-gap-75 u-mb-50">
          <ServiceIcon id={t.icon || t.id} size={20} badge />
          <h3 className="u-m-0 u-fs-110">
            <button
              type="button"
              className="link-btn stretched-card-trigger u-text-inherit u-fw-inherit u-fs-inherit u-text-decoration-none"
              onClick={() => selectTab(t.id)}
            >
              {t.label}
            </button>
          </h3>
        </div>
        <p className="muted u-m-0 u-fs-90 u-leading-1p45">
          {t.description}
        </p>
      </div>
      <div className="u-fs-90 u-fw-600 u-text-primary" aria-hidden="true">
        {t.actionLabel}
      </div>
    </div>
  );
}

export default function ServiceDirectory({ visibleTabs, serviceCategory, setServiceCategory, selectTab }) {
  return (
    <>
      <div className="between section-band u-gap-50 u-wrap-wrap">
        <h2 className="u-m-0 u-fs-110">City Services</h2>
        <div className="category-chip-bar u-mb-0" role="group" aria-label="Filter city services by category">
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
        className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-290px-1fr u-gap-100"
      >
        {(serviceCategory !== 'all'
          ? visibleTabs.filter((t) => categoryOf(t) === serviceCategory)
          : visibleTabs
        ).map((t) => (
          <ServiceTile key={t.id} t={t} selectTab={selectTab} />
        ))}
      </div>
    </>
  );
}
