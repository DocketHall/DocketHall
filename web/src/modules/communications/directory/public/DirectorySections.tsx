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
import type { CityLocation, CommunityResource, Faq, PublicBoardSeat, PublicContact } from '../../types.js';

export function ContactSections({ elected, staff }: { elected: PublicContact[]; staff: PublicContact[] }) {
  return (
    <>
      {elected.length > 0 && (
        <div>
          <h2 className="panel-title">City Council &amp; Elected Officials</h2>
          <ul className="card-grid">
            {elected.map((c) => (
              <li key={c.id} className="surface box-pad">
                <h3 className="block-title flush-bottom">{c.name}</h3>
                {c.title_role && <div className="muted small-text">{c.title_role}</div>}
                {c.email && <div className="small-text gap-above-sm"><a href={`mailto:${c.email}`} className="tap-link">{c.email}</a></div>}
                {c.phone && <div className="small-text gap-above-sm"><a href={`tel:${c.phone}`} className="tap-link">{c.phone}</a></div>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {staff.length > 0 && (
        <div>
          <h2 className="panel-title">City Staff &amp; Departments</h2>
          <ul className="card-grid">
            {staff.map((c) => (
              <li key={c.id} className="panel box-pad">
                <h3 className="block-title flush-bottom">{c.name}</h3>
                {(c.title_role || c.department) && (
                  <div className="muted small-text">
                    {[c.title_role, c.department].filter(Boolean).join(' · ')}
                  </div>
                )}
                {c.email && <div className="small-text gap-above-sm"><a href={`mailto:${c.email}`} className="tap-link">{c.email}</a></div>}
                {c.phone && <div className="small-text gap-above-sm"><a href={`tel:${c.phone}`} className="tap-link">{c.phone}</a></div>}
                {c.office_hours && <div className="muted small-text gap-above-sm">Hours: {c.office_hours}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

interface ResourceSectionProps {
  resources: CommunityResource[];
  categories: string[];
  resourceCat: string;
  setResourceCat: (category: string) => void;
}

export function ResourceSection({ resources, categories: resourceCategories, resourceCat, setResourceCat }: ResourceSectionProps) {
  return (
    <>
      {(resources.length > 0 || resourceCat) && (
        <div>
          <div className="between wraps-row">
            <h2 className="card-title">Local Business &amp; Community Resource Directory</h2>
            {(resourceCategories.length > 1 || resourceCat) && (
              <div className="cluster">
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
            <ul className="card-grid">
              {resources.map((r) => (
                <li
                  key={r.id}
                  className={`${r.is_featured ? 'box-info' : 'panel'} box-pad`}
                >
                  <div className="between align-top gap-sm">
                    <h3 className="block-title flush-bottom">{r.name}</h3>
                    <span className="badge neutral small-text">{r.category}</span>
                  </div>
                  {r.description && (
                    <p className="muted-small gap-below-sm flush-top">{r.description}</p>
                  )}
                  {r.address && <div className="muted small-text">{r.address}</div>}
                  {r.hours && <div className="muted small-text gap-above-sm">Hours: {r.hours}</div>}
                  <div className="cluster gap-above-sm small-text">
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

export function LocationSection({ locations }: { locations: CityLocation[] }) {
  return (
    <>
      {locations.length > 0 && (
        <div>
          <h2 className="panel-title">City Locations, Parks &amp; Trails</h2>
          <ul className="card-grid">
            {locations.map((loc) => (
              <li key={loc.id} className="panel box-pad">
                <div className="between align-top gap-sm">
                  <h3 className="block-title flush-bottom">{loc.name}</h3>
                  <span className="badge neutral small-text">{loc.category}</span>
                </div>
                {loc.description && <p className="muted-small gap-below-sm flush-top">{loc.description}</p>}
                {loc.address && <div className="muted small-text">{loc.address}</div>}
                {loc.hours && <div className="muted small-text gap-above-sm">Hours: {loc.hours}</div>}
                {loc.amenities && <div className="muted help-text">Amenities: {loc.amenities}</div>}
                <div className="cluster-center gap-above-sm small-text">
                  {loc.ada_accessible && <span className="badge active small-text">ADA Accessible</span>}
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

export function BoardSection({ boards }: { boards: PublicBoardSeat[] }) {
  return (
    <>
      {boards.length > 0 && (
        <div>
          <h2 className="panel-title">Boards &amp; Commissions</h2>
          <ul className="card-grid">
            {boards.map((b) => (
              <li key={b.id} className={`${b.is_vacant ? 'box-warn' : 'panel'} box-pad`}>
                <div className="between gap-sm">
                  <h3 className="block-title flush-bottom">{b.board_name}</h3>
                  {b.is_vacant && <span className="badge draft">Vacant Seat</span>}
                </div>
                {b.seat_name && <div className="muted small-text">{b.seat_name}</div>}
                {!b.is_vacant && b.member_name && <div className="small-text gap-above-sm">{b.member_name}</div>}
                {(b.term_start || b.term_end) && (
                  <div className="muted small-text gap-above-sm">Term: {formatDateOnly(b.term_start, '—')} – {formatDateOnly(b.term_end, '—')}</div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export interface FaqGroup {
  category: string;
  items: Faq[];
}

export function FaqSection({ groups: faqGroups }: { groups: FaqGroup[] }) {
  return (
    <>
      {faqGroups.length > 0 && (
        <div>
          <h2 className="panel-title">Frequently Asked Questions</h2>
          <div className="stack">
            {faqGroups.map((grp) => (
              <div key={grp.category} className="panel box-pad">
                <h3 className="kicker gap-below-sm flush-top">
                  {grp.category}
                </h3>
                {grp.items.map((fq) => (
                  <details key={fq.id} className="divided">
                    <summary className="disclosure">{fq.question}</summary>
                    <p className="muted keep-lines gap-around">{fq.answer}</p>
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
