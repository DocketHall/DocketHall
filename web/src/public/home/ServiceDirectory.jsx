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
      className="card service-tile"
      style={{
        cursor: 'pointer',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        gap: '.75rem',
        marginBottom: 0,
      }}
    >
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', marginBottom: '.45rem' }}>
          <ServiceIcon id={t.id} size={20} badge />
          <h3 style={{ margin: 0, fontSize: '1.1rem' }}>
            <button
              type="button"
              className="link-btn stretched-card-trigger"
              onClick={() => selectTab(t.id)}
              style={{ color: 'inherit', fontWeight: 'inherit', fontSize: 'inherit', textDecoration: 'none' }}
            >
              {t.label}
            </button>
          </h3>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: '.92rem', lineHeight: 1.45 }}>
          {t.description}
        </p>
      </div>
      <div style={{ fontSize: '.9rem', fontWeight: 600, color: 'var(--cd-primary)' }} aria-hidden="true">
        {t.actionLabel}
      </div>
    </div>
  );
}

export default function ServiceDirectory({ visibleTabs, serviceCategory, setServiceCategory, selectTab }) {
  return (
    <>
      <div className="between section-band" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
        <h2 style={{ margin: 0, fontSize: '1.15rem' }}>City Services</h2>
        <div className="category-chip-bar" role="group" aria-label="Filter city services by category" style={{ marginBottom: 0 }}>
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
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 290px), 1fr))',
          gap: '1rem',
        }}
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
