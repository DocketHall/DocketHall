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

export function DirectoryPublicTab({ features = {}, initialItemId = '', onItemChange }) {
  const [q, setQ] = useState('');
  const [subTab, setSubTab] = useState(initialItemId || 'all');
  useEffect(() => { setSubTab(initialItemId || 'all'); }, [initialItemId]);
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
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <p className="muted" style={{ margin: 0 }}>
            Find City Council &amp; staff contacts{features.resources !== false ? ', local businesses, community resources,' : ''} and FAQs.
          </p>
          <input
            aria-label={features.resources !== false ? 'Search contacts, businesses, resources, or FAQs' : 'Search contacts or FAQs'}
            placeholder={features.resources !== false ? 'Search contacts, businesses, resources, or FAQs…' : 'Search contacts or FAQs…'}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            style={{ width: 'min(100%, 370px)' }}
          />
        </div>

        <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', marginBottom: '.9rem' }}>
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
              onClick={() => {
                setSubTab(t.id);
                onItemChange?.(t.id === 'all' ? '' : t.id);
              }}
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
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            {showContacts && elected.length > 0 && (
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

            {showContacts && staff.length > 0 && (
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

            {showResources && (data.resources.length > 0 || resourceCat) && (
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
                {data.resources.length === 0 ? (
                  <EmptyState>No matching resources in this category.</EmptyState>
                ) : (
                  <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 260px), 1fr))', gap: '.65rem' }}>
                    {data.resources.map((r) => (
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

            {showLocations && data.locations.length > 0 && (
              <div>
                <h2 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>City Locations, Parks &amp; Trails</h2>
                <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 260px), 1fr))', gap: '.65rem' }}>
                  {data.locations.map((loc) => (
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

            {showBoards && data.boards.length > 0 && (
              <div>
                <h2 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Boards &amp; Commissions</h2>
                <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 240px), 1fr))', gap: '.65rem' }}>
                  {data.boards.map((b) => (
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

            {showFaqs && faqGroups.length > 0 && (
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
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <p className="muted" style={{ margin: 0 }}>
            Read city news flashes, public hearing notices{features.bids !== false ? ', open RFPs/bids' : ''}{features.jobs !== false ? ', and job postings' : ''}.
          </p>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            <select aria-label="Filter notices by category" value={cat} onChange={(e) => setCat(e.target.value)} style={{ width: 'auto' }}>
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
              style={{ width: 'min(100%, 240px)' }}
            />
          </div>
        </div>

        {list.error && <LoadError message={list.error} onRetry={list.reload} />}
        {list.loading && !items.length ? (
          <LoadingSkeleton variant="table" label="Loading notices…" />
        ) : items.length === 0 ? !list.error && (
          <EmptyState>No active notices, news, bids, or job postings right now.</EmptyState>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.75rem' }}>
            {items.map((n) => {
              const isOpen = expandedId === n.id;
              return (
                <div
                  key={n.id}
                  style={{
                    border: '1px solid var(--cd-slate-200)',
                    borderRadius: 8,
                    padding: '.85rem 1rem',
                    background: n.is_pinned ? 'var(--cd-amber-50)' : 'var(--cd-white)',
                  }}
                >
                  <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap', marginBottom: '.35rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem', flexWrap: 'wrap' }}>
                      <span className="badge neutral">{catLabels[n.category] || n.category}</span>
                      {n.is_pinned && <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>Pinned</span>}
                      {n.department && <span className="muted" style={{ fontSize: '.82rem' }}>{n.department}</span>}
                    </div>
                    <span className="muted" style={{ fontSize: '.82rem' }}>
                      Posted {formatLocalDate(n.publish_at)}
                      {n.deadline_at ? ` · Deadline: ${formatDateOnly(n.deadline_at)}` : ''}
                    </span>
                  </div>
                  <h2 style={{ margin: '0 0 .3rem', fontSize: '1.05rem' }}>{n.title}</h2>
                  {n.summary && <p style={{ margin: '0 0 .45rem', color: 'var(--cd-steel)', fontSize: '.92rem' }}>{n.summary}</p>}
                  {n.attachment_url && n.attachment_alt && (
                    <p className="muted" style={{ margin: '0 0 .45rem', fontSize: '.85rem' }}>Attached picture: {n.attachment_alt}</p>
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
                          className="btn sm"
                          style={{ marginLeft: '.4rem' }}
                        >
                          View Attachment / PDF
                        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
                      )}
                      {companionIds.has(n.id) && (
                        <a
                          href={`/api/pdf/public/companions/notice/${n.id}`}
                          target="_blank"
                          rel="noreferrer"
                          className="btn sm"
                          style={{ marginLeft: '.4rem' }}
                        >
                          Accessible HTML
                        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
                      )}
                      {updatingIds.has(n.id) && (
                        <span className="muted" style={{ marginLeft: '.4rem', fontSize: '.82rem' }}>Accessible version being updated</span>
                      )}
                      {(n.category === 'job' || n.category === 'bid') && (
                        <button
                          type="button"
                          className="btn sm primary"
                          aria-expanded={respondId === n.id}
                          aria-label={`${n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}: ${n.title}`}
                          style={{ marginLeft: '.4rem' }}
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
                          style={{ marginTop: '.65rem', padding: '.75rem', border: '1px solid var(--cd-slate-300)', borderRadius: 8, background: 'var(--cd-slate-50)', display: 'grid', gap: '.5rem' }}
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
                          <div className="row" style={{ gap: '.5rem' }}>
                            <label style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
                              <span>Full Name *</span>
                              <input name="applicant_name" required autoComplete="name" value={respForm.applicant_name} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_name: value })); }} />
                            </label>
                            <label style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
                              <span>Email</span>
                              <input name="applicant_email" type="email" autoComplete="email" value={respForm.applicant_email} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_email: value })); }} />
                            </label>
                            <label style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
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
                            {respMsg && <span className="muted" style={{ fontSize: '.86rem' }}>{respMsg}</span>}
                          </div>
                          <FormError error={respErr} />
                        </form>
                      )}
                      {(n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
                        <span style={{ marginLeft: '.4rem' }}>
                          <RequestAccessibleVersionButton
                            documentTitle={n.title}
                            documentUrl={`/notices/${n.id}`}
                            sourceType="notice"
                            sourceId={n.id}
                          />
                        </span>
                      )}
                      {isOpen && (
                        <div style={{ marginTop: '.65rem', paddingTop: '.6rem', borderTop: '1px solid var(--cd-slate-200)', fontSize: '.9rem', lineHeight: 1.55 }}>
                          {n.body && <pre style={{ margin: '0 0 .5rem', whiteSpace: 'pre-wrap', fontFamily: 'inherit' }}>{n.body}</pre>}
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
