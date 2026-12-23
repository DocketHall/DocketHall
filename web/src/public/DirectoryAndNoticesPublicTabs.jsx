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


import React, { useCallback, useEffect, useState } from 'react';
import { announce } from '../core/announce.js';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import { usePageTitle } from '../core/pageTitle.js';
import RequestAccessibleVersionButton from '../core/RequestAccessibleVersionButton.jsx';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';
import { safeHttpUrl } from '../core/safeUrl.js';
import LoadingSkeleton from '../core/LoadingSkeleton.jsx';
import EmptyState from '../core/EmptyState.jsx';
import { formatDateOnly, formatLocalDate } from '../core/api.js';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import LoadError from '../core/LoadError.jsx';
import { LoadMore } from '../modules/records/shared/ListStatus.jsx';
import { publicFetch } from '../modules/records/shared/publicFetch.js';
import { usePagedList } from '../modules/records/shared/usePagedList.js';
import { usePublicResource } from '../modules/records/shared/usePublicResource.js';
import { publicData } from '../core/publicRequest.js';

const NOTICES_PAGE_SIZE = 100;

export function DirectoryPublicTab({ features = {} }) {
  const [q, setQ] = useState('');
  const [subTab, setSubTab] = useState('all');
  const [resourceCat, setResourceCat] = useState('');

  const params = new URLSearchParams();
  if (q.trim()) params.set('q', q.trim());
  if (resourceCat) params.set('resource_category', resourceCat);
  const qs = params.toString();
  const directory = usePublicResource(`/api/directory/public${qs ? `?${qs}` : ''}`, {
    delay: q ? 150 : 0,
    fallback: 'The directory could not be loaded.',
  });
  const data = { contacts: [], faqs: [], resources: [], boards: [], locations: [], ...directory.data };

  const entryCount = data.contacts.length + data.faqs.length + data.resources.length + data.boards.length + data.locations.length;
  useResultAnnouncement(`${q}|${resourceCat}`, directory.loading ? null : countFound(entryCount, 'directory entry', 'directory entries'));
  const elected = data.contacts.filter((c) => c.is_elected);
  const staff = data.contacts.filter((c) => !c.is_elected);
  const resourceCategories = Array.from(new Set(data.resources.map((r) => r.category).filter(Boolean)));
  const faqGroups = [];
  const groupMap = new Map();
  for (const fq of data.faqs) {
    const cat = fq.category || 'General';
    if (!groupMap.has(cat)) {
      const g = { category: cat, items: [] };
      groupMap.set(cat, g);
      faqGroups.push(g);
    }
    groupMap.get(cat).items.push(fq);
  }

  const showContacts = subTab === 'all' || subTab === 'contacts';
  const showResources = features.resources !== false && (subTab === 'all' || subTab === 'resources');
  const showBoards = subTab === 'all' || subTab === 'boards';
  const showLocations = subTab === 'all' || subTab === 'locations';
  const showFaqs = subTab === 'all' || subTab === 'faqs';

  return (
    <div className="u-display-flex u-flex-direction-column u-gap-1rem">
      <div className="card">
        <div className="between u-margin-bottom-0p75rem u-flex-wrap-wrap u-gap-0p5rem">
          <p className="muted u-margin-0">
            Find City Council &amp; staff contacts{features.resources !== false ? ', local businesses, community resources,' : ''} and FAQs.
          </p>
          <input
            aria-label={features.resources !== false ? 'Search contacts, businesses, resources, or FAQs' : 'Search contacts or FAQs'}
            placeholder={features.resources !== false ? 'Search contacts, businesses, resources, or FAQs…' : 'Search contacts or FAQs…'}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="u-width-min-100pct-370px"
          />
        </div>

        <div className="u-display-flex u-gap-0p4rem u-flex-wrap-wrap u-margin-bottom-0p9rem">
          {[
            { id: 'all', label: 'All' },
            { id: 'contacts', label: `Staff & Council (${data.contacts.length})` },
            ...(features.resources !== false ? [{ id: 'resources', label: `Local Business & Resources (${data.resources.length})` }] : []),
            { id: 'boards', label: `Boards & Commissions (${data.boards.length})` },
            { id: 'locations', label: `Locations & Parks (${data.locations.length})` },
            { id: 'faqs', label: `FAQs (${data.faqs.length})` },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              aria-pressed={subTab === t.id}
              className={`category-chip${subTab === t.id ? ' active' : ''}`}
              onClick={() => setSubTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>

        {directory.error ? (
          <LoadError message={directory.error} onRetry={directory.reload} />
        ) : directory.loading ? (
          <LoadingSkeleton variant="table" label="Loading directory, resources & FAQs…" />
        ) : (
          <div className="u-display-flex u-flex-direction-column u-gap-1p25rem">
            {showContacts && elected.length > 0 && (
              <div>
                <h2 className="u-margin-0-0-0p5rem u-font-size-1p05rem">City Council &amp; Elected Officials</h2>
                <ul className="u-list-style-none u-margin-0 u-padding-0 u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-230px-1fr u-gap-0p65rem">
                  {elected.map((c) => (
                    <li key={c.id} className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p75rem u-background-slate-50">
                      <h3 className="u-margin-0 u-font-size-1rem u-display-inline">{c.name}</h3>
                      {c.title_role && <div className="muted u-font-size-0p85rem">{c.title_role}</div>}
                      {c.email && <div className="u-font-size-0p84rem u-margin-top-4px"><a href={`mailto:${c.email}`} className="u-display-inline-flex u-align-items-center u-min-height-24px">{c.email}</a></div>}
                      {c.phone && <div className="u-font-size-0p84rem u-margin-top-2px"><a href={`tel:${c.phone}`} className="u-display-inline-flex u-align-items-center u-min-height-24px">{c.phone}</a></div>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {showContacts && staff.length > 0 && (
              <div>
                <h2 className="u-margin-0-0-0p5rem u-font-size-1p05rem">City Staff &amp; Departments</h2>
                <ul className="u-list-style-none u-margin-0 u-padding-0 u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-230px-1fr u-gap-0p65rem">
                  {staff.map((c) => (
                    <li key={c.id} className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p75rem u-background-white">
                      <h3 className="u-margin-0 u-font-size-1rem u-display-inline">{c.name}</h3>
                      {(c.title_role || c.department) && (
                        <div className="muted u-font-size-0p85rem">
                          {[c.title_role, c.department].filter(Boolean).join(' · ')}
                        </div>
                      )}
                      {c.email && <div className="u-font-size-0p84rem u-margin-top-4px"><a href={`mailto:${c.email}`} className="u-display-inline-flex u-align-items-center u-min-height-24px">{c.email}</a></div>}
                      {c.phone && <div className="u-font-size-0p84rem u-margin-top-2px"><a href={`tel:${c.phone}`} className="u-display-inline-flex u-align-items-center u-min-height-24px">{c.phone}</a></div>}
                      {c.office_hours && <div className="muted u-font-size-0p8rem u-margin-top-2px">Hours: {c.office_hours}</div>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {showResources && (data.resources.length > 0 || resourceCat) && (
              <div>
                <div className="between u-margin-bottom-0p5rem u-flex-wrap-wrap u-gap-0p5rem">
                  <h2 className="u-margin-0 u-font-size-1rem">Local Business &amp; Community Resource Directory</h2>
                  {(resourceCategories.length > 1 || resourceCat) && (
                    <div className="u-display-flex u-gap-0p35rem u-flex-wrap-wrap">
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
                {data.resources.length === 0 ? (
                  <EmptyState>No matching resources in this category.</EmptyState>
                ) : (
                  <ul className="u-list-style-none u-margin-0 u-padding-0 u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-0p65rem">
                    {data.resources.map((r) => (
                      <li
                        key={r.id}
                        className="u-padding-0p8rem" style={{ border: r.is_featured ? '1.5px solid var(--c-0891b2)' : '1px solid var(--c-slate-200)', borderRadius: 8, background: r.is_featured ? 'var(--c-teal-50)' : 'var(--c-white)' }}
                      >
                        <div className="between u-gap-0p4rem u-align-items-flex-start">
                          <h3 className="u-margin-0 u-font-size-1rem u-display-inline">{r.name}</h3>
                          <span className="badge neutral u-font-size-0p72rem">{r.category}</span>
                        </div>
                        {r.description && (
                          <p className="u-margin-0p35rem-0-0p4rem u-font-size-0p86rem u-color-334e68">{r.description}</p>
                        )}
                        {r.address && <div className="muted u-font-size-0p82rem">{r.address}</div>}
                        {r.hours && <div className="muted u-font-size-0p8rem u-margin-top-2px">Hours: {r.hours}</div>}
                        <div className="u-display-flex u-gap-0p65rem u-flex-wrap-wrap u-margin-top-0p4rem u-font-size-0p83rem">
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

            {showLocations && data.locations.length > 0 && (
              <div>
                <h2 className="u-margin-0-0-0p5rem u-font-size-1rem">City Locations, Parks &amp; Trails</h2>
                <ul className="u-list-style-none u-margin-0 u-padding-0 u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-0p65rem">
                  {data.locations.map((loc) => (
                    <li key={loc.id} className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p8rem u-background-white">
                      <div className="between u-gap-0p4rem u-align-items-flex-start">
                        <h3 className="u-margin-0 u-font-size-1rem u-display-inline">{loc.name}</h3>
                        <span className="badge neutral u-font-size-0p72rem">{loc.category}</span>
                      </div>
                      {loc.description && <p className="u-margin-0p35rem-0-0p4rem u-font-size-0p86rem u-color-334e68">{loc.description}</p>}
                      {loc.address && <div className="muted u-font-size-0p82rem">{loc.address}</div>}
                      {loc.hours && <div className="muted u-font-size-0p8rem u-margin-top-2px">Hours: {loc.hours}</div>}
                      {loc.amenities && <div className="muted u-font-size-0p8rem u-margin-top-4px">Amenities: {loc.amenities}</div>}
                      <div className="u-display-flex u-gap-0p5rem u-flex-wrap-wrap u-align-items-center u-margin-top-0p45rem u-font-size-0p82rem">
                        {loc.ada_accessible && <span className="badge active u-font-size-0p72rem">ADA Accessible</span>}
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

            {showBoards && data.boards.length > 0 && (
              <div>
                <h2 className="u-margin-0-0-0p5rem u-font-size-1rem">Boards &amp; Commissions</h2>
                <ul className="u-list-style-none u-margin-0 u-padding-0 u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-240px-1fr u-gap-0p65rem">
                  {data.boards.map((b) => (
                    <li key={b.id} className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p75rem" style={{ background: b.is_vacant ? 'var(--c-amber-50)' : 'var(--c-white)' }}>
                      <div className="between u-gap-0p4rem">
                        <h3 className="u-margin-0 u-font-size-1rem u-display-inline">{b.board_name}</h3>
                        {b.is_vacant && <span className="badge draft">Vacant Seat</span>}
                      </div>
                      {b.seat_name && <div className="muted u-font-size-0p84rem">{b.seat_name}</div>}
                      {!b.is_vacant && b.member_name && <div className="u-font-size-0p88rem u-margin-top-4px">{b.member_name}</div>}
                      {(b.term_start || b.term_end) && (
                        <div className="muted u-font-size-0p78rem u-margin-top-2px">Term: {formatDateOnly(b.term_start, '—')} – {formatDateOnly(b.term_end, '—')}</div>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {showFaqs && faqGroups.length > 0 && (
              <div>
                <h2 className="u-margin-0-0-0p5rem u-font-size-1rem">Frequently Asked Questions</h2>
                <div className="u-display-flex u-flex-direction-column u-gap-0p65rem">
                  {faqGroups.map((grp) => (
                    <div key={grp.category} className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p75rem u-background-white">
                      <h3 className="u-margin-0-0-0p4rem u-font-size-0p8rem u-font-weight-700 u-text-transform-uppercase u-color-slate-600">
                        {grp.category}
                      </h3>
                      {grp.items.map((fq) => (
                        <details key={fq.id} className="u-border-top-1px-solid-slate-100 u-padding-0p4rem-0">
                          <summary className="u-cursor-pointer u-font-weight-600 u-font-size-0p92rem">{fq.question}</summary>
                          <p className="u-margin-0p4rem-0-0p2rem-2 u-color-334e68 u-font-size-0p9rem u-white-space-pre-wrap">{fq.answer}</p>
                        </details>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {data.contacts.length === 0 && data.faqs.length === 0 && data.resources.length === 0 && (
              <EmptyState>No directory entries, community resources, or FAQs published yet.</EmptyState>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function NoticesPublicTab({ me = null, features = {}, initialItemId = '', onItemChange }) {
  const initialContact = loadKnownContact(me);
  const [companionIds, setCompanionIds] = useState(() => new Set());
  const [updatingIds, setUpdatingIds] = useState(() => new Set());
  const [cat, setCat] = useState('');
  const [q, setQ] = useState('');
  const [expandedId, setExpandedId] = useState(() => (initialItemId ? Number(initialItemId) || null : null));
  const [respondId, setRespondId] = useState(null);
  const [respForm, setRespForm] = useState({
    applicant_name: initialContact.name,
    applicant_email: initialContact.email,
    applicant_phone: initialContact.phone,
    organization: initialContact.organization,
    cover_note: '',
  });
  useEffect(() => {
    if (me?.email) {
      setRespForm((f) => (f.applicant_email ? f : { ...f, applicant_email: me.email.trim() }));
    }
  }, [me?.email]);
  const [respMsg, setRespMsg] = useState('');
  const [respErr, setRespErr] = useState(null);
  const [responding, setResponding] = useState(false);

  const loadPage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (cat) params.set('category', cat);
    if (q.trim()) params.set('q', q.trim());
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const rows = await publicFetch(`/api/notices/public${qs ? `?${qs}` : ''}`, { fallback: 'Notices could not be loaded.' });
    return Array.isArray(rows) ? rows : [];
  }, [cat, q]);
  const list = usePagedList(loadPage, { pageSize: NOTICES_PAGE_SIZE, delay: q ? 150 : 0 });
  const { items } = list;
  useResultAnnouncement(`${cat}|${q}`, list.loading ? null : countFound(items.length, 'notice'));
  usePageTitle(items.find((n) => n.id === expandedId)?.title);

  useEffect(() => {
    publicData('/api/pdf/public/companions?source_type=notice', { items: [] })
      .then((d) => {
        setCompanionIds(new Set((d.items || []).map((c) => Number(c.source_id))));
        setUpdatingIds(new Set((d.updating || []).map((c) => Number(c.source_id))));
      })
      .catch(() => setCompanionIds(new Set()));
  }, []);

  useEffect(() => {
    setExpandedId(initialItemId ? (Number(initialItemId) || null) : null);
  }, [initialItemId]);

  const catLabels = {
    news: 'City News',
    public_notice: 'Public Notice',
    bid: 'Bid / RFP',
    job: 'Job Opening',
  };

  return (
    <div className="u-display-flex u-flex-direction-column u-gap-1rem">
      <div className="card">
        <div className="between u-margin-bottom-0p75rem u-flex-wrap-wrap u-gap-0p5rem">
          <p className="muted u-margin-0">
            Read city news flashes, public hearing notices{features.bids !== false ? ', open RFPs/bids' : ''}{features.jobs !== false ? ', and job postings' : ''}.
          </p>
          <div className="u-display-flex u-gap-0p5rem u-flex-wrap-wrap">
            <select aria-label="Filter notices by category" value={cat} onChange={(e) => setCat(e.target.value)} className="u-width-auto">
              <option value="">All Categories</option>
              <option value="news">City News</option>
              <option value="public_notice">Public Notices</option>
              {features.bids !== false && <option value="bid">Bids &amp; RFPs</option>}
              {features.jobs !== false && <option value="job">Job Openings</option>}
            </select>
            <input
              aria-label={features.bids !== false && features.jobs !== false ? 'Search notices, bids, and jobs' : 'Search notices'}
              placeholder={features.bids !== false && features.jobs !== false ? 'Search notices, bids, jobs…' : 'Search notices…'}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="u-width-min-100pct-240px"
            />
          </div>
        </div>

        {list.error && <LoadError message={list.error} onRetry={list.reload} />}
        {list.loading && !items.length ? (
          <LoadingSkeleton variant="table" label="Loading notices…" />
        ) : items.length === 0 ? !list.error && (
          <EmptyState>No active notices, news, bids, or job postings right now.</EmptyState>
        ) : (
          <div className="u-display-flex u-flex-direction-column u-gap-0p75rem">
            {items.map((n) => {
              const isOpen = expandedId === n.id;
              return (
                <div
                  key={n.id}
                  className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p85rem-1rem" style={{ background: n.is_pinned ? 'var(--c-amber-50)' : 'var(--c-white)' }}
                >
                  <div className="between u-gap-0p5rem u-flex-wrap-wrap u-margin-bottom-0p35rem">
                    <div className="u-display-flex u-align-items-center u-gap-0p45rem u-flex-wrap-wrap">
                      <span className="badge neutral">{catLabels[n.category] || n.category}</span>
                      {n.is_pinned && <span className="badge u-background-amber-100 u-color-amber-800">Pinned</span>}
                      {n.department && <span className="muted u-font-size-0p82rem">{n.department}</span>}
                    </div>
                    <span className="muted u-font-size-0p82rem">
                      Posted {formatLocalDate(n.publish_at)}
                      {n.deadline_at ? ` · Deadline: ${formatDateOnly(n.deadline_at)}` : ''}
                    </span>
                  </div>
                  <h2 className="u-margin-0-0-0p3rem u-font-size-1p05rem">{n.title}</h2>
                  {n.summary && <p className="u-margin-0-0-0p45rem u-color-334e68 u-font-size-0p92rem">{n.summary}</p>}
                  {n.attachment_url && n.attachment_alt && (
                    <p className="muted u-margin-0-0-0p45rem u-font-size-0p85rem">Attached picture: {n.attachment_alt}</p>
                  )}
                  {(n.body || n.contact_info || n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
                    <div>
                      <button
                        type="button"
                        className="btn sm"
                        aria-expanded={isOpen}
                        aria-label={`${isOpen ? 'Hide Details' : 'Read Full Details'}: ${n.title}`}
                        onClick={() => {
                          const nextId = isOpen ? null : n.id;
                          setExpandedId(nextId);
                          onItemChange?.(nextId ? String(nextId) : '');
                        }}
                      >
                        {isOpen ? 'Hide Details' : 'Read Full Details'}
                      </button>
                      {n.attachment_url && (
                        <a
                          href={safeHttpUrl(n.attachment_url) || '#'}
                          target="_blank"
                          rel="noreferrer"
                          className="btn sm u-margin-left-0p4rem"
                        >
                          View Attachment / PDF
                        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
                      )}
                      {companionIds.has(n.id) && (
                        <a
                          href={`/api/pdf/public/companions/notice/${n.id}`}
                          target="_blank"
                          rel="noreferrer"
                          className="btn sm u-margin-left-0p4rem"
                        >
                          Accessible HTML
                        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
                      )}
                      {updatingIds.has(n.id) && (
                        <span className="muted u-margin-left-0p4rem u-font-size-0p82rem">Accessible version being updated</span>
                      )}
                      {(n.category === 'job' || n.category === 'bid') && (
                        <button
                          type="button"
                          className="btn sm primary u-margin-left-0p4rem"
                          aria-expanded={respondId === n.id}
                          aria-label={`${n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}: ${n.title}`}
                          onClick={() => {
                            setRespMsg('');
                            setRespErr(null);
                            setRespondId(respondId === n.id ? null : n.id);
                          }}
                        >
                          {n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}
                        </button>
                      )}
                      {respondId === n.id && (
                        <form
                          className="u-margin-top-0p65rem u-padding-0p75rem u-border-1px-solid-slate-300 u-border-radius-8px u-background-slate-50 u-display-grid u-gap-0p5rem"
                          onSubmit={async (e) => {
                            e.preventDefault();
                            if (responding) return;
                            setRespMsg('');
                            setRespErr(null);
                            setResponding(true);
                            try {
                              await publicFetch(`/api/notices/public/${n.id}/respond`, { body: respForm, fallback: 'Submission failed' });
                              saveKnownContact({
                                name: respForm.applicant_name,
                                email: respForm.applicant_email,
                                phone: respForm.applicant_phone,
                                organization: respForm.organization,
                              });
                              setRespForm((f) => ({ ...f, cover_note: '' }));
                              const thanks = n.category === 'job' ? 'Application submitted!' : 'Plan-holder registration recorded!';
                              setRespMsg(thanks);
                              announce(thanks);
                            } catch (err2) {
                              setRespErr(err2.message ? err2 : 'Submission failed');
                            } finally {
                              setResponding(false);
                            }
                          }}
                        >
                          <strong>{n.category === 'job' ? 'Online Job Application' : 'Vendor / Plan-Holder Registration'}</strong>
                          <div className="row u-gap-0p5rem">
                            <label className="u-flex-1 u-min-width-min-100pct-180px">
                              <span>Full Name *</span>
                              <input name="applicant_name" required autoComplete="name" value={respForm.applicant_name} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_name: value })); }} />
                            </label>
                            <label className="u-flex-1 u-min-width-min-100pct-180px">
                              <span>Email</span>
                              <input name="applicant_email" type="email" autoComplete="email" value={respForm.applicant_email} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_email: value })); }} />
                            </label>
                            <label className="u-flex-1 u-min-width-min-100pct-180px">
                              <span>Phone</span>
                              <input name="applicant_phone" type="tel" autoComplete="tel" value={respForm.applicant_phone} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_phone: value })); }} />
                            </label>
                          </div>
                          {n.category === 'bid' && (
                            <label>
                              <span>Company / Organization</span>
                              <input name="organization" autoComplete="organization" value={respForm.organization} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, organization: value })); }} />
                            </label>
                          )}
                          <label>
                            <span>{n.category === 'job' ? 'Qualifications or cover note' : 'Notes or trade categories'}</span>
                            <textarea name="cover_note" rows={2} value={respForm.cover_note} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, cover_note: value })); }} />
                          </label>
                          <div className="actions">
                            <BusyButton type="submit" className="btn sm primary" busy={responding}>{responding ? 'Submitting…' : 'Submit'}</BusyButton>
                            {respMsg && <span className="muted u-font-size-0p86rem">{respMsg}</span>}
                          </div>
                          <FormError error={respErr} />
                        </form>
                      )}
                      {(n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
                        <span className="u-margin-left-0p4rem">
                          <RequestAccessibleVersionButton
                            documentTitle={n.title}
                            documentUrl={`/notices/${n.id}`}
                            sourceType="notice"
                            sourceId={n.id}
                          />
                        </span>
                      )}
                      {isOpen && (
                        <div className="u-margin-top-0p65rem u-padding-top-0p6rem u-border-top-1px-solid-slate-200 u-font-size-0p9rem u-line-height-1p55">
                          {n.body && <pre className="u-margin-0-0-0p5rem u-white-space-pre-wrap u-font-family-inherit">{n.body}</pre>}
                          {n.contact_info && <div><strong>Contact / How to Submit:</strong> {n.contact_info}</div>}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
        <LoadMore list={list} noun="notices" />
      </div>
    </div>
  );
}
