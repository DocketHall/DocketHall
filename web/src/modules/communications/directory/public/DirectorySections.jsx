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
          <h2 className="u-m-0-0-p5rem u-fs-105">City Council &amp; Elected Officials</h2>
          <ul className="u-list-style-none u-m-0 u-p-0 u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-230px-1fr u-gap-65">
            {elected.map((c) => (
              <li key={c.id} className="u-border-1px-solid-slate-200 u-radius-8px u-p-75 u-bg-slate-50">
                <h3 className="u-m-0 u-fs-100 u-display-inline">{c.name}</h3>
                {c.title_role && <div className="muted u-fs-85">{c.title_role}</div>}
                {c.email && <div className="u-display-inline-flex u-items-center u-minh-24px"><a href={`mailto:${c.email}`} className="u-display-inline-flex u-items-center u-minh-24px">{c.email}</a></div>}
                {c.phone && <div className="u-display-inline-flex u-items-center u-minh-24px"><a href={`tel:${c.phone}`} className="u-display-inline-flex u-items-center u-minh-24px">{c.phone}</a></div>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {staff.length > 0 && (
        <div>
          <h2 className="u-m-0-0-p5rem u-fs-105">City Staff &amp; Departments</h2>
          <ul className="u-list-style-none u-m-0 u-p-0 u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-230px-1fr u-gap-65">
            {staff.map((c) => (
              <li key={c.id} className="u-border-1px-solid-slate-200 u-radius-8px u-p-75 u-bg-white">
                <h3 className="u-m-0 u-fs-100 u-display-inline">{c.name}</h3>
                {(c.title_role || c.department) && (
                  <div className="muted u-fs-85">
                    {[c.title_role, c.department].filter(Boolean).join(' · ')}
                  </div>
                )}
                {c.email && <div className="u-display-inline-flex u-items-center u-minh-24px"><a href={`mailto:${c.email}`} className="u-display-inline-flex u-items-center u-minh-24px">{c.email}</a></div>}
                {c.phone && <div className="u-display-inline-flex u-items-center u-minh-24px"><a href={`tel:${c.phone}`} className="u-display-inline-flex u-items-center u-minh-24px">{c.phone}</a></div>}
                {c.office_hours && <div className="muted u-fs-80 u-mt-2px">Hours: {c.office_hours}</div>}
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
          <div className="between u-mb-50 u-wrap-wrap u-gap-50">
            <h2 className="u-m-0 u-fs-100">Local Business &amp; Community Resource Directory</h2>
            {(resourceCategories.length > 1 || resourceCat) && (
              <div className="u-display-flex u-gap-35 u-wrap-wrap">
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
            <ul className="u-list-style-none u-m-0 u-p-0 u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-65">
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
                  <div className="between u-gap-40 u-items-flex-start">
                    <h3 className="u-m-0 u-fs-100 u-display-inline">{r.name}</h3>
                    <span className="badge neutral u-fs-72">{r.category}</span>
                  </div>
                  {r.description && (
                    <p className="u-m-p35rem-0-p4rem u-fs-86 u-text-steel">{r.description}</p>
                  )}
                  {r.address && <div className="muted u-fs-82">{r.address}</div>}
                  {r.hours && <div className="muted u-fs-80 u-mt-2px">Hours: {r.hours}</div>}
                  <div className="u-display-flex u-gap-65 u-wrap-wrap u-mt-40 u-fs-83">
                    {r.phone && <a href={`tel:${r.phone}`}>{r.phone}</a>}
                    {r.email && <a href={`mailto:${r.email}`}>{r.email}</a>}
                    {safeHttpUrl(r.website_url) && <a href={safeHttpUrl(r.website_url)} target="_blank" rel="noreferrer">Visit Website <span aria-hidden="true">↗</span><span className="sr-only"> for {r.name} (opens in new tab)</span></a>}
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
          <h2 className="u-m-0-0-p5rem u-fs-100">City Locations, Parks &amp; Trails</h2>
          <ul className="u-list-style-none u-m-0 u-p-0 u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-65">
            {locations.map((loc) => (
              <li key={loc.id} className="u-border-1px-solid-slate-200 u-radius-8px u-p-80 u-bg-white">
                <div className="between u-gap-40 u-items-flex-start">
                  <h3 className="u-m-0 u-fs-100 u-display-inline">{loc.name}</h3>
                  <span className="badge neutral u-fs-72">{loc.category}</span>
                </div>
                {loc.description && <p className="u-m-p35rem-0-p4rem u-fs-86 u-text-steel">{loc.description}</p>}
                {loc.address && <div className="muted u-fs-82">{loc.address}</div>}
                {loc.hours && <div className="muted u-fs-80 u-mt-2px">Hours: {loc.hours}</div>}
                {loc.amenities && <div className="muted u-fs-80 u-mt-4px">Amenities: {loc.amenities}</div>}
                <div className="u-display-flex u-gap-50 u-wrap-wrap u-items-center u-mt-45 u-fs-82">
                  {loc.ada_accessible && <span className="badge active u-fs-72">ADA Accessible</span>}
                  {loc.phone && <a href={`tel:${loc.phone}`}>{loc.phone}</a>}
                  {loc.address && (
                    <a href={`https://www.openstreetmap.org/search?query=${encodeURIComponent(loc.address)}`} target="_blank" rel="noreferrer">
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
          <h2 className="u-m-0-0-p5rem u-fs-100">Boards &amp; Commissions</h2>
          <ul className="u-list-style-none u-m-0 u-p-0 u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-240px-1fr u-gap-65">
            {boards.map((b) => (
              <li key={b.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.75rem', background: b.is_vacant ? 'var(--cd-amber-50)' : 'var(--cd-white)' }}>
                <div className="between u-gap-40">
                  <h3 className="u-m-0 u-fs-100 u-display-inline">{b.board_name}</h3>
                  {b.is_vacant && <span className="badge draft">Vacant Seat</span>}
                </div>
                {b.seat_name && <div className="muted u-fs-84">{b.seat_name}</div>}
                {!b.is_vacant && b.member_name && <div className="u-fs-88 u-mt-4px">{b.member_name}</div>}
                {(b.term_start || b.term_end) && (
                  <div className="muted u-fs-78 u-mt-2px">Term: {formatDateOnly(b.term_start, '—')} – {formatDateOnly(b.term_end, '—')}</div>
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
          <h2 className="u-m-0-0-p5rem u-fs-100">Frequently Asked Questions</h2>
          <div className="u-display-flex u-dir-column u-gap-65">
            {faqGroups.map((grp) => (
              <div key={grp.category} className="u-border-1px-solid-slate-200 u-radius-8px u-p-75 u-bg-white">
                <h3 className="u-m-0-0-p4rem u-fs-80 u-fw-700 u-text-transform-uppercase u-text-slate-600">
                  {grp.category}
                </h3>
                {grp.items.map((fq) => (
                  <details key={fq.id} className="u-border-top-1px-solid-slate-100 u-p-p4rem-0">
                    <summary className="u-cursor-pointer u-fw-600 u-fs-92">{fq.question}</summary>
                    <p className="u-m-p4rem-0-p2rem u-text-steel u-fs-90 u-white-space-pre-wrap">{fq.answer}</p>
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
