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
import { formatDateOnly } from '../../../../core/api.js';
import EmptyState from '../../../../core/EmptyState.jsx';
import { safeHttpUrl } from '../../../../core/safeUrl.js';

export function ContactSections({ elected, staff }) {
  return (
    <>
      {elected.length > 0 && (
        <div>
          <h2 className="com-entry-title">City Council &amp; Elected Officials</h2>
          <ul className="com-grid com-plain-list">
            {elected.map((c) => (
              <li key={c.id} className="surface com-tile">
                <h3 className="com-item-title">{c.name}</h3>
                {c.title_role && <div className="muted com-detail">{c.title_role}</div>}
                {c.email && <div className="com-detail com-subline"><a href={`mailto:${c.email}`} className="tap-link">{c.email}</a></div>}
                {c.phone && <div className="com-detail com-subline"><a href={`tel:${c.phone}`} className="tap-link">{c.phone}</a></div>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {staff.length > 0 && (
        <div>
          <h2 className="com-entry-title">City Staff &amp; Departments</h2>
          <ul className="com-grid com-plain-list">
            {staff.map((c) => (
              <li key={c.id} className="panel com-tile">
                <h3 className="com-item-title">{c.name}</h3>
                {(c.title_role || c.department) && (
                  <div className="muted com-detail">
                    {[c.title_role, c.department].filter(Boolean).join(' · ')}
                  </div>
                )}
                {c.email && <div className="com-detail com-subline"><a href={`mailto:${c.email}`} className="tap-link">{c.email}</a></div>}
                {c.phone && <div className="com-detail com-subline"><a href={`tel:${c.phone}`} className="tap-link">{c.phone}</a></div>}
                {c.office_hours && <div className="muted com-meta com-subline">Hours: {c.office_hours}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export function ResourceSection({ resources, categories: resourceCategories, resourceCat, setResourceCat }) {
  return (
    <>
      {(resources.length > 0 || resourceCat) && (
        <div>
          <div className="between wraps-row">
            <h2 className="com-card-title">Local Business &amp; Community Resource Directory</h2>
            {(resourceCategories.length > 1 || resourceCat) && (
              <div className="com-tags">
                <button
                  type="button"
                  aria-pressed={resourceCat === ''}
                  className={`category-chip${resourceCat === '' ? ' active' : ''}`}
                  onClick={() => setResourceCat('')}
                >
                  All Categories
                </button>
                {resourceCategories.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    aria-pressed={resourceCat === cat}
                    className={`category-chip${resourceCat === cat ? ' active' : ''}`}
                    onClick={() => setResourceCat(cat)}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            )}
          </div>
          {resources.length === 0 ? (
            <EmptyState>No matching resources in this category.</EmptyState>
          ) : (
            <ul className="com-grid com-plain-list">
              {resources.map((r) => (
                <li
                  key={r.id}
                  style={{
                    border: r.is_featured ? '1.5px solid var(--cd-cyan-600)' : '1px solid var(--cd-slate-200)',
                    borderRadius: 8,
                    padding: '.8rem',
                    background: r.is_featured ? 'var(--cd-teal-50)' : 'var(--cd-white)',
                  }}
                >
                  <div className="between com-entry-head">
                    <h3 className="com-item-title">{r.name}</h3>
                    <span className="badge neutral com-tag">{r.category}</span>
                  </div>
                  {r.description && (
                    <p className="com-summary">{r.description}</p>
                  )}
                  {r.address && <div className="muted com-meta">{r.address}</div>}
                  {r.hours && <div className="muted com-meta com-subline">Hours: {r.hours}</div>}
                  <div className="cluster com-links com-detail">
                    {r.phone && <a href={`tel:${r.phone}`} className="tap-link">{r.phone}</a>}
                    {r.email && <a href={`mailto:${r.email}`} className="tap-link">{r.email}</a>}
                    {safeHttpUrl(r.website_url) && <a className="tap-link" href={safeHttpUrl(r.website_url)} target="_blank" rel="noreferrer">Visit Website <span aria-hidden="true">↗</span><span className="sr-only"> for {r.name} (opens in new tab)</span></a>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </>
  );
}

export function LocationSection({ locations }) {
  return (
    <>
      {locations.length > 0 && (
        <div>
          <h2 className="panel-title">City Locations, Parks &amp; Trails</h2>
          <ul className="com-grid com-plain-list">
            {locations.map((loc) => (
              <li key={loc.id} className="panel com-tile">
                <div className="between com-entry-head">
                  <h3 className="com-item-title">{loc.name}</h3>
                  <span className="badge neutral com-tag">{loc.category}</span>
                </div>
                {loc.description && <p className="com-summary">{loc.description}</p>}
                {loc.address && <div className="muted com-meta">{loc.address}</div>}
                {loc.hours && <div className="muted com-meta com-subline">Hours: {loc.hours}</div>}
                {loc.amenities && <div className="muted help-text">Amenities: {loc.amenities}</div>}
                <div className="cluster-center com-links com-meta">
                  {loc.ada_accessible && <span className="badge active com-tag">ADA Accessible</span>}
                  {loc.phone && <a href={`tel:${loc.phone}`} className="tap-link">{loc.phone}</a>}
                  {loc.address && (
                    <a className="tap-link" href={`https://www.openstreetmap.org/search?query=${encodeURIComponent(loc.address)}`} target="_blank" rel="noreferrer">
                      Map <span aria-hidden="true">↗</span>
                    <span className="sr-only"> for {loc.name} (opens in new tab)</span></a>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export function BoardSection({ boards }) {
  return (
    <>
      {boards.length > 0 && (
        <div>
          <h2 className="panel-title">Boards &amp; Commissions</h2>
          <ul className="com-grid com-plain-list">
            {boards.map((b) => (
              <li key={b.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.75rem', background: b.is_vacant ? 'var(--cd-amber-50)' : 'var(--cd-white)' }}>
                <div className="between com-tight-row">
                  <h3 className="com-item-title">{b.board_name}</h3>
                  {b.is_vacant && <span className="badge draft">Vacant Seat</span>}
                </div>
                {b.seat_name && <div className="muted com-detail">{b.seat_name}</div>}
                {!b.is_vacant && b.member_name && <div className="com-body com-subline">{b.member_name}</div>}
                {(b.term_start || b.term_end) && (
                  <div className="muted com-meta com-subline">Term: {formatDateOnly(b.term_start, '—')} – {formatDateOnly(b.term_end, '—')}</div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export function FaqSection({ groups: faqGroups }) {
  return (
    <>
      {faqGroups.length > 0 && (
        <div>
          <h2 className="panel-title">Frequently Asked Questions</h2>
          <div className="stack">
            {faqGroups.map((grp) => (
              <div key={grp.category} className="panel com-tile">
                <h3 className="com-group-label">
                  {grp.category}
                </h3>
                {grp.items.map((fq) => (
                  <details key={fq.id} className="com-faq">
                    <summary className="com-question">{fq.question}</summary>
                    <p className="com-answer">{fq.answer}</p>
                  </details>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  );
}
