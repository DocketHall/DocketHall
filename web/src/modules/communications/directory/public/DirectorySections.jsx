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
          <h2 style={{ margin: '0 0 .5rem', fontSize: '1.05rem' }}>City Council &amp; Elected Officials</h2>
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 230px), 1fr))', gap: '.65rem' }}>
            {elected.map((c) => (
              <li key={c.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.75rem', background: 'var(--cd-slate-50)' }}>
                <h3 style={{ margin: 0, fontSize: '1rem', display: 'inline' }}>{c.name}</h3>
                {c.title_role && <div className="muted" style={{ fontSize: '.85rem' }}>{c.title_role}</div>}
                {c.email && <div style={{ fontSize: '.84rem', marginTop: 4 }}><a href={`mailto:${c.email}`} style={{ display: 'inline-flex', alignItems: 'center', minHeight: 24 }}>{c.email}</a></div>}
                {c.phone && <div style={{ fontSize: '.84rem', marginTop: 2 }}><a href={`tel:${c.phone}`} style={{ display: 'inline-flex', alignItems: 'center', minHeight: 24 }}>{c.phone}</a></div>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {staff.length > 0 && (
        <div>
          <h2 style={{ margin: '0 0 .5rem', fontSize: '1.05rem' }}>City Staff &amp; Departments</h2>
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 230px), 1fr))', gap: '.65rem' }}>
            {staff.map((c) => (
              <li key={c.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.75rem', background: 'var(--cd-white)' }}>
                <h3 style={{ margin: 0, fontSize: '1rem', display: 'inline' }}>{c.name}</h3>
                {(c.title_role || c.department) && (
                  <div className="muted" style={{ fontSize: '.85rem' }}>
                    {[c.title_role, c.department].filter(Boolean).join(' · ')}
                  </div>
                )}
                {c.email && <div style={{ fontSize: '.84rem', marginTop: 4 }}><a href={`mailto:${c.email}`} style={{ display: 'inline-flex', alignItems: 'center', minHeight: 24 }}>{c.email}</a></div>}
                {c.phone && <div style={{ fontSize: '.84rem', marginTop: 2 }}><a href={`tel:${c.phone}`} style={{ display: 'inline-flex', alignItems: 'center', minHeight: 24 }}>{c.phone}</a></div>}
                {c.office_hours && <div className="muted" style={{ fontSize: '.8rem', marginTop: 2 }}>Hours: {c.office_hours}</div>}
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
          <div className="between" style={{ marginBottom: '.5rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 style={{ margin: 0, fontSize: '1rem' }}>Local Business &amp; Community Resource Directory</h2>
            {(resourceCategories.length > 1 || resourceCat) && (
              <div style={{ display: 'flex', gap: '.35rem', flexWrap: 'wrap' }}>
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
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 260px), 1fr))', gap: '.65rem' }}>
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
                  <div className="between" style={{ gap: '.4rem', alignItems: 'flex-start' }}>
                    <h3 style={{ margin: 0, fontSize: '1rem', display: 'inline' }}>{r.name}</h3>
                    <span className="badge neutral" style={{ fontSize: '.72rem' }}>{r.category}</span>
                  </div>
                  {r.description && (
                    <p style={{ margin: '.35rem 0 .4rem', fontSize: '.86rem', color: 'var(--cd-steel)' }}>{r.description}</p>
                  )}
                  {r.address && <div className="muted" style={{ fontSize: '.82rem' }}>{r.address}</div>}
                  {r.hours && <div className="muted" style={{ fontSize: '.8rem', marginTop: 2 }}>Hours: {r.hours}</div>}
                  <div style={{ display: 'flex', gap: '.65rem', flexWrap: 'wrap', marginTop: '.4rem', fontSize: '.83rem' }}>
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
          <h2 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>City Locations, Parks &amp; Trails</h2>
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 260px), 1fr))', gap: '.65rem' }}>
            {locations.map((loc) => (
              <li key={loc.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.8rem', background: 'var(--cd-white)' }}>
                <div className="between" style={{ gap: '.4rem', alignItems: 'flex-start' }}>
                  <h3 style={{ margin: 0, fontSize: '1rem', display: 'inline' }}>{loc.name}</h3>
                  <span className="badge neutral" style={{ fontSize: '.72rem' }}>{loc.category}</span>
                </div>
                {loc.description && <p style={{ margin: '.35rem 0 .4rem', fontSize: '.86rem', color: 'var(--cd-steel)' }}>{loc.description}</p>}
                {loc.address && <div className="muted" style={{ fontSize: '.82rem' }}>{loc.address}</div>}
                {loc.hours && <div className="muted" style={{ fontSize: '.8rem', marginTop: 2 }}>Hours: {loc.hours}</div>}
                {loc.amenities && <div className="muted" style={{ fontSize: '.8rem', marginTop: 4 }}>Amenities: {loc.amenities}</div>}
                <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center', marginTop: '.45rem', fontSize: '.82rem' }}>
                  {loc.ada_accessible && <span className="badge active" style={{ fontSize: '.72rem' }}>ADA Accessible</span>}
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
          <h2 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Boards &amp; Commissions</h2>
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 240px), 1fr))', gap: '.65rem' }}>
            {boards.map((b) => (
              <li key={b.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.75rem', background: b.is_vacant ? 'var(--cd-amber-50)' : 'var(--cd-white)' }}>
                <div className="between" style={{ gap: '.4rem' }}>
                  <h3 style={{ margin: 0, fontSize: '1rem', display: 'inline' }}>{b.board_name}</h3>
                  {b.is_vacant && <span className="badge draft">Vacant Seat</span>}
                </div>
                {b.seat_name && <div className="muted" style={{ fontSize: '.84rem' }}>{b.seat_name}</div>}
                {!b.is_vacant && b.member_name && <div style={{ fontSize: '.88rem', marginTop: 4 }}>{b.member_name}</div>}
                {(b.term_start || b.term_end) && (
                  <div className="muted" style={{ fontSize: '.78rem', marginTop: 2 }}>Term: {formatDateOnly(b.term_start, '—')} – {formatDateOnly(b.term_end, '—')}</div>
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
          <h2 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Frequently Asked Questions</h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.65rem' }}>
            {faqGroups.map((grp) => (
              <div key={grp.category} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.75rem', background: 'var(--cd-white)' }}>
                <h3 style={{ margin: '0 0 .4rem', fontSize: '.8rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--cd-slate-600)' }}>
                  {grp.category}
                </h3>
                {grp.items.map((fq) => (
                  <details key={fq.id} style={{ borderTop: '1px solid var(--cd-slate-100)', padding: '.4rem 0' }}>
                    <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: '.92rem' }}>{fq.question}</summary>
                    <p style={{ margin: '.4rem 0 .2rem', color: 'var(--cd-steel)', fontSize: '.9rem', whiteSpace: 'pre-wrap' }}>{fq.answer}</p>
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
