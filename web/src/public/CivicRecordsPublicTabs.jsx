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


import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { formatSize, formatDateOnly } from '../core/api.js';
import DataTable from '../core/DataTable.jsx';
import LoadingSkeleton from '../core/LoadingSkeleton.jsx';
import EmptyState from '../core/EmptyState.jsx';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import RequestAccessibleVersionButton from '../core/RequestAccessibleVersionButton.jsx';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import { isExternalHttpUrl, safeHttpUrl } from '../core/safeUrl.js';
import ServiceIcon from '../core/ServiceIcon.jsx';
import StatusBadge, { formatStatusLabel } from '../core/StatusBadge.jsx';
import Pagination, { usePagination } from '../core/Pagination.jsx';
import CodeLibraryViewer from '../modules/codification/CodeLibraryViewer.jsx';
import LoadError from '../core/LoadError.jsx';
import { LoadMore } from '../modules/records/shared/ListStatus.jsx';
import { publicFetch } from '../modules/records/shared/publicFetch.js';
import { usePagedList } from '../modules/records/shared/usePagedList.js';
import { usePublicResource } from '../modules/records/shared/usePublicResource.js';
import { publicData, publicRequest } from '../core/publicRequest.js';
import { onHashChange } from '../core/router.js';

const REQUIRED_DOCS = [
  ['requires_plans', 'Plans'],
  ['requires_survey', 'Site survey'],
  ['requires_coi', 'Certificate of insurance'],
];

const EMPTY_CATALOG = { settings: {}, types: [], uses: [] };
const RECORDS_PAGE_SIZE = 200;
const FILE_LINK_STYLE = { display: 'inline-block', padding: '2px 0', fontSize: '.88rem', overflowWrap: 'anywhere', wordBreak: 'break-word' };

function PermitLookupCard() {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState('');

  // The footer's "Track Permit Status" link opens this page at the lookup.
  const inputRef = useRef(null);
  useEffect(() => {
    const focusLookup = () => {
      if (location.hash === '#permit-status') inputRef.current?.focus();
    };
    focusLookup();
    return onHashChange(focusLookup);
  }, []);

  const searchPermits = async (e) => {
    e.preventDefault();
    if (busy) return;
    if (q.trim().length < 2) {
      setHint('Enter at least 2 characters to search.');
      return;
    }
    setHint('');
    setBusy(true);
    try {
      const r = await publicRequest(`/api/permits/public/lookup?q=${encodeURIComponent(q.trim())}`);
      const d = await r.json().catch(() => null);
      if (!r.ok || !Array.isArray(d)) {
        setRows(null);
        setHint(r.status === 429 ? 'Too many searches. Please wait a minute and try again.' : 'Permit search is unavailable right now. Please try again.');
        return;
      }
      setRows(d);
    } catch {
      setRows(null);
      setHint('Unable to reach the server. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" id="permit-status">
      <h2 style={{ marginTop: 0 }}>Check Permit Status</h2>
      <p className="muted" style={{ marginTop: 0, fontSize: '.88rem' }}>
        Look up public permit status by Permit # (e.g. <code>PRM-2026-0001</code>) or street address.
      </p>
      <form onSubmit={searchPermits} className="row" style={{ alignItems: 'flex-end', marginBottom: '.75rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 'min(100%, 220px)' }}>
          <label htmlFor="permit-lookup-q">Permit # or Property Address</label>
          <input
            id="permit-lookup-q"
            ref={inputRef}
            aria-describedby={hint ? 'permit-lookup-hint' : undefined}
            aria-invalid={hint.startsWith('Enter at least') || undefined}
            placeholder="e.g. PRM-2026- or 123 Lake Ave"
            value={q}
            onChange={(e) => { setQ(e.target.value); if (hint) setHint(''); }}
          />
        </div>
        <BusyButton type="submit" className="btn primary" busy={busy}>
          {busy ? 'Searching…' : 'Check Status'}
        </BusyButton>
      </form>
      <div role="status">
        {hint && <div id="permit-lookup-hint" className="error-msg" style={{ marginBottom: '.65rem' }}>{hint}</div>}
      </div>
      <div role="status" aria-live="polite">
      {Array.isArray(rows) && (
        rows.length === 0 ? (
          <EmptyState>No matching permits found.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Check Permit Status" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Check Permit Status">
            <thead>
              <tr><th scope="col">Permit #</th><th scope="col">Type / Use</th><th scope="col">Property Address</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.permit_number}>
                  <td><strong>{p.permit_number}</strong></td>
                  <td>{p.permit_type_name} — {p.permit_use_name}</td>
                  <td>{p.property_address || '—'}</td>
                  <td><StatusBadge status={p.status} /></td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )
      )}
      </div>
    </div>
  );
}

export function PermitsPublicTab({ me, onRequireAuth }) {
  const catalogRes = usePublicResource('/api/permits/public/catalog', { fallback: 'The permit catalog could not be loaded.' });
  const catalog = catalogRes.data || EMPTY_CATALOG;
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');

  const typesById = useMemo(() => {
    const map = {};
    for (const t of catalog.types || []) map[t.id] = t;
    return map;
  }, [catalog.types]);

  const filteredUses = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (catalog.uses || []).filter((u) => {
      if (typeFilter && String(u.permit_type_id) !== typeFilter) return false;
      if (!q) return true;
      const t = typesById[u.permit_type_id];
      return `${t?.name || ''} ${u.name} ${u.description || ''}`.toLowerCase().includes(q);
    });
  }, [catalog.uses, typeFilter, search, typesById]);

  const pg = usePagination(filteredUses, 24);
  const s = catalog.settings || {};

  function handleApply(typeId, useId) {
    const target = `/app/permits-apply?type=${encodeURIComponent(typeId)}&use=${encodeURIComponent(useId)}`;
    if (me) {
      const safeUrl = safeHttpUrl(target);
      if (safeUrl) location.assign(safeUrl);
    } else {
      onRequireAuth(target, false, 'Sign in or create a free applicant account to submit and track permit applications.');
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {(s.general_instructions || s.required_documents_note || s.fee_schedule_url || s.payment_instructions || s.payment_url) && (
        <div className="card">
          {s.general_instructions && (
            <>
              <h2 style={{ marginTop: 0 }}>General Instructions</h2>
              <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '0 0 1rem', lineHeight: 1.5 }}>{s.general_instructions}</pre>
            </>
          )}
          {s.required_documents_note && (
            <>
              <h3>Required Documents</h3>
              <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '0 0 1rem', lineHeight: 1.5 }}>{s.required_documents_note}</pre>
            </>
          )}
          {(s.fee_schedule_url || s.payment_instructions || s.payment_url) && (
            <div>
              <h3>Permit Payment &amp; Fee Schedule</h3>
              {s.payment_instructions && <p className="muted" style={{ marginTop: 0 }}>{s.payment_instructions}</p>}
              <div className="actions">
                {isExternalHttpUrl(s.payment_url) && (
                  <a className="btn sm primary" href={safeHttpUrl(s.payment_url)} target="_blank" rel="noreferrer">Online Payment<span className="sr-only"> (opens in new tab)</span></a>
                )}
                {safeHttpUrl(s.fee_schedule_url) && (
                  <a className="btn sm" href={safeHttpUrl(s.fee_schedule_url)} target="_blank" rel="noreferrer">{s.fee_schedule_label || 'Fee Schedule'}<span className="sr-only"> (opens in new tab)</span></a>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      <PermitLookupCard />

      <div className="card">
        <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', marginBottom: '1rem' }}>
          <ServiceIcon id="permits" size={20} badge />
          <h2 style={{ margin: 0 }}>Search Permits &amp; Apply Online</h2>
        </div>
        <div className="row" style={{ marginBottom: '1rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="pub-permit-search">Search Permit Type or Use</label>
            <input id="pub-permit-search" placeholder="e.g. Fence, Deck, Plumbing, Sign…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 180 }}>
            <label htmlFor="pub-permit-type">Permit Category</label>
            <select id="pub-permit-type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="">All Categories</option>
              {(catalog.types || []).map((t) => <option key={t.id} value={String(t.id)}>{t.name}</option>)}
            </select>
          </div>
        </div>
        {catalogRes.error && <LoadError message={catalogRes.error} onRetry={catalogRes.reload} />}
        {catalogRes.data && (
        <p className="muted" role="status" aria-live="polite" style={{ margin: '0 0 .75rem', fontSize: '.84rem' }}>
          Showing {filteredUses.length} matching permit type{filteredUses.length === 1 ? '' : 's'}
        </p>
        )}
        {catalogRes.loading ? (
          <LoadingSkeleton variant="table" label="Loading permit types…" />
        ) : !filteredUses.length ? !catalogRes.error && (
          <EmptyState role="status">No matching permit types found.</EmptyState>
        ) : (
          <div className="card-grid-auto" role="region" aria-label="Public permit types and fees">
            {pg.pageItems.map((u) => {
              const t = typesById[u.permit_type_id];
              const reqDocs = REQUIRED_DOCS.filter(([key]) => u[key]).map(([, label]) => label);
              return (
                <article
                  key={u.id}
                  style={{
                    border: '1px solid var(--cd-border-interactive)',
                    borderRadius: 16,
                    padding: '1.15rem 1.25rem',
                    background: 'var(--cd-white)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    gap: '.75rem',
                  }}
                >
                  <div>
                    {t?.name && (
                      <span className="badge neutral" style={{ marginBottom: '.4rem', display: 'inline-block' }}>
                        {t.name}
                      </span>
                    )}
                    <h3 style={{ margin: '0 0 .3rem', fontSize: '1.02rem' }}>{u.name}</h3>
                    {u.description && (
                      <p className="muted" style={{ margin: '0 0 .5rem', fontSize: '.88rem', lineHeight: 1.45 }}>
                        {u.description}
                      </p>
                    )}
                    <p style={{ margin: 0, fontSize: '.88rem' }}>
                      <strong>Bring:</strong> {reqDocs.length ? reqDocs.join(', ') : 'Application form only'}
                    </p>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.5rem', flexWrap: 'wrap', paddingTop: '.55rem', borderTop: '1px solid var(--cd-slate-100)' }}>
                    <span style={{ fontSize: '.86rem', fontWeight: 600, color: 'var(--cd-slate-800)' }}>
                      {u.fee_amount || 'Fee assessed on review'}
                    </span>
                    <button
                      type="button"
                      className="btn sm pill primary"
                      aria-label={`Apply Online for ${t?.name ? `${t.name} — ` : ''}${u.name}`}
                      onClick={() => handleApply(u.permit_type_id, u.id)}
                    >
                      Apply Online
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
        <Pagination
          page={pg.page}
          totalPages={pg.totalPages}
          totalItems={pg.totalItems}
          pageSize={pg.pageSize}
          onPageChange={pg.setPage}
          onPageSizeChange={pg.setPageSize}
          pageSizeOptions={[24, 48, 96]}
        />
      </div>
    </div>
  );
}

export function CodePublicTab({ branding = {}, initialSection = '' }) {
  return <CodeLibraryViewer branding={branding} standalone={false} initialSection={initialSection} />;
}

export function RecordsPublicTab({ me = null, features = {} }) {
  const initialContact = loadKnownContact(me);
  const [updatingIds, setUpdatingIds] = useState(() => new Set());
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const [year, setYear] = useState('');
  const [showFoia, setShowFoia] = useState(false);
  const [foiaForm, setFoiaForm] = useState({
    requester_name: initialContact.name,
    requester_email: initialContact.email,
    requester_phone: initialContact.phone,
    subject: '',
    description: '',
  });
  useEffect(() => {
    if (me?.email) {
      setFoiaForm((f) => (f.requester_email ? f : { ...f, requester_email: me.email.trim() }));
    }
  }, [me?.email]);
  const [foiaResult, setFoiaResult] = useState(null);
  const [foiaErr, setFoiaErr] = useState(null);
  const [foiaSubmitting, setFoiaSubmitting] = useState(false);
  const [foiaLookupNum, setFoiaLookupNum] = useState('');
  const [foiaLookupRes, setFoiaLookupRes] = useState(null);

  useEffect(() => {
    publicData('/api/pdf/public/companions?source_type=record', null)
      .then((d) => setUpdatingIds(new Set((d?.updating || []).map((c) => Number(c.source_id)))))
      .catch(() => {});
  }, []);

  const loadPage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (category) params.set('category', category);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const d = await publicFetch(`/api/records/public${qs ? `?${qs}` : ''}`, { fallback: 'Public records could not be loaded.' });
    return Array.isArray(d) ? d : (d.items || []);
  }, [q, category]);
  const list = usePagedList(loadPage, { pageSize: RECORDS_PAGE_SIZE, delay: q ? 200 : 0 });
  const { items } = list;

  const yearOptions = useMemo(() => {
    const set = new Set();
    for (const r of items) {
      const y = (r.effective_date || r.created_at || '').slice(0, 4);
      if (/^\d{4}$/.test(y)) set.add(y);
    }
    return [...set].sort((a, b) => b.localeCompare(a));
  }, [items]);

  const visibleItems = useMemo(() => {
    if (!year) return items;
    return items.filter((r) => (r.effective_date || r.created_at || '').startsWith(year));
  }, [items, year]);
  const pg = usePagination(visibleItems, 25);
  useResultAnnouncement(`${q}|${category}|${year}`, list.loading ? null : countFound(visibleItems.length, 'record'));

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: '1rem' }}>
        <p className="muted" style={{ margin: 0 }}>Publicly published municipal contracts, resolutions, ordinances, and agreements.{' '}
          <a href="/api/pdf/public/archive?format=html">Document archive</a>
        </p>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', maxWidth: '100%', minWidth: 0, flex: '1 1 280px' }}>
          <input aria-label="Search public records" placeholder="Search doc #, title, counterparty…" value={q} onChange={(e) => setQ(e.target.value)} style={{ flex: '1 1 180px', minWidth: 0, maxWidth: '100%' }} />
          <select aria-label="Filter by Category" value={category} onChange={(e) => setCategory(e.target.value)} style={{ width: 'auto', maxWidth: '100%' }}>
            <option value="">All Categories</option>
            {['Contract', 'Resolution', 'Ordinance', 'Agreement', 'Easement', 'Policy', 'Other'].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select aria-label="Filter by Year" value={year} onChange={(e) => setYear(e.target.value)} style={{ width: 'auto', maxWidth: '100%' }}>
            <option value="">All Years</option>
            {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          {features.foia_requests !== false && (
            <button type="button" className="btn sm" aria-expanded={showFoia} onClick={() => setShowFoia((v) => !v)}>
              {showFoia ? 'Hide Data Request' : '+ Request Public Record (FOIA)'}
            </button>
          )}
        </div>
      </div>

      {features.foia_requests !== false && showFoia && (
        <div style={{ marginBottom: '1rem', padding: '1rem', border: '1px solid var(--cd-border-interactive)', borderRadius: 12, background: 'var(--cd-slate-50)' }}>
          <h2 style={{ marginTop: 0, fontSize: '1.08rem' }}>Submit or Track a Public Records (FOIA / Data Practices) Request</h2>
          <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.82rem' }}>Fields marked with * are required.</p>
          <form
            className="row"
            style={{ gap: '.6rem', alignItems: 'flex-end', marginBottom: '.75rem' }}
            onSubmit={async (e) => {
              e.preventDefault();
              if (foiaSubmitting) return;
              setFoiaErr(null);
              setFoiaSubmitting(true);
              try {
                setFoiaResult(await publicFetch('/api/records/requests/public', {
                  body: foiaForm,
                  fallback: 'Unable to submit public records request.',
                }));
                saveKnownContact({
                  name: foiaForm.requester_name,
                  email: foiaForm.requester_email,
                  phone: foiaForm.requester_phone,
                });
                setFoiaForm((f) => ({ ...f, subject: '', description: '' }));
              } catch (err) {
                setFoiaErr(err);
              } finally {
                setFoiaSubmitting(false);
              }
            }}
          >
            <div style={{ flex: '1 1 100%' }}>
              <FormError
                error={foiaErr}
                fields={{ requester_name: 'foia-req-name', requester_email: 'foia-req-email', subject: 'foia-req-subject', description: 'foia-req-details' }}
              />
            </div>
            <div className="field" style={{ flex: '1 1 160px', minWidth: 0 }}>
              <label htmlFor="foia-req-name">Your Name *</label>
              <input id="foia-req-name" required autoComplete="name" placeholder="Your Name" value={foiaForm.requester_name} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, requester_name: value })); }} />
            </div>
            <div className="field" style={{ flex: '1 1 170px', minWidth: 0 }}>
              <label htmlFor="foia-req-email">Email</label>
              <input id="foia-req-email" type="email" autoComplete="email" placeholder="you@example.com" value={foiaForm.requester_email} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, requester_email: value })); }} />
            </div>
            <div className="field" style={{ flex: '2 1 200px', minWidth: 0 }}>
              <label htmlFor="foia-req-subject">Records Subject *</label>
              <input id="foia-req-subject" required placeholder="Records Subject" value={foiaForm.subject} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, subject: value })); }} />
            </div>
            <div className="field" style={{ flex: '2 1 200px', minWidth: 0 }}>
              <label htmlFor="foia-req-details">Details / Date Range</label>
              <input id="foia-req-details" placeholder="Details / Date Range" value={foiaForm.description} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, description: value })); }} />
            </div>
            <BusyButton type="submit" className="btn sm primary" busy={foiaSubmitting}>{foiaSubmitting ? 'Submitting…' : 'Submit Request'}</BusyButton>
          </form>
          {foiaResult && (
            <div role="status" style={{ padding: '.5rem .75rem', background: 'var(--cd-green-100)', borderRadius: 6, marginBottom: '.65rem', fontSize: '.9rem' }}>
              Submitted <strong>{foiaResult.request_number}</strong> — Target Response Date: <strong>{formatDateOnly(foiaResult.due_date)}</strong>
            </div>
          )}
          <div style={{ display: 'flex', gap: '.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
            <label className="labelled-field">
              <span>Track public records request number</span>
              <input aria-label="Track public records request number" placeholder="Track Request # (e.g. PRR-2026-0001)" value={foiaLookupNum} onChange={(e) => setFoiaLookupNum(e.target.value)} style={{ width: 'min(100%, 290px)' }} />
            </label>
            <button
              type="button"
              className="btn sm"
              onClick={async () => {
                if (!foiaLookupNum.trim()) return;
                try {
                  setFoiaLookupRes(await publicFetch(
                    `/api/records/requests/public-lookup?request_number=${encodeURIComponent(foiaLookupNum.trim())}`,
                    { fallback: 'The status could not be checked. Please try again.' },
                  ));
                } catch (err) {
                  setFoiaLookupRes({ error: err.message });
                }
              }}
            >
              Check Status
            </button>
            <span role="status" style={{ fontSize: '.88rem' }}>
              {foiaLookupRes && (
                <>
                {foiaLookupRes.error ? foiaLookupRes.error : (
                  <>
                    {foiaLookupRes.request_number}: {formatStatusLabel(foiaLookupRes.status)} (Due {formatDateOnly(foiaLookupRes.due_date, '—')})
                    {foiaLookupRes.fulfillment_filename && (foiaLookupRes.status === 'ready' || foiaLookupRes.status === 'fulfilled') && (
                      <> · <a href={`/api/records/requests/public-download/${encodeURIComponent(foiaLookupRes.request_number)}`} target="_blank" rel="noreferrer">Download {foiaLookupRes.fulfillment_filename}<span className="sr-only"> (opens in new tab)</span></a></>
                    )}
                  </>
                )}
                </>
              )}
            </span>
          </div>
        </div>
      )}

      {list.error && <LoadError message={list.error} onRetry={list.reload} />}
      {list.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading public records…" />
      ) : !visibleItems.length ? !list.error && (
        <EmptyState role="status">No public repository documents match your search.</EmptyState>
      ) : (
        <>
        <div className="card-grid-auto" role="region" aria-label="Public contracts, resolutions, and records">
          {pg.pageItems.map((r) => (
            <article
              key={r.id}
              style={{
                border: '1px solid var(--cd-border)',
                borderRadius: 12,
                padding: '1rem 1.1rem',
                background: 'var(--cd-white)',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '.65rem',
                minWidth: 0,
              }}
            >
              <div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.35rem', alignItems: 'center', marginBottom: '.4rem' }}>
                  <span className="badge info">{r.category}</span>
                  {r.doc_number && <span className="muted" style={{ fontSize: '.82rem', fontWeight: 600 }}>{r.doc_number}</span>}
                  {r.effective_date && <span className="muted" style={{ fontSize: '.8rem' }}>· {formatDateOnly(r.effective_date)}</span>}
                </div>
                <h2 style={{ margin: '0 0 .3rem', fontSize: '1.02rem', overflowWrap: 'anywhere' }}>{r.title}</h2>
                {r.counterparty && (
                  <p className="muted" style={{ margin: '0 0 .3rem', fontSize: '.85rem' }}>
                    <strong>Counterparty:</strong> {r.counterparty}
                  </p>
                )}
                {r.notes && (
                  <p className="muted" style={{ margin: 0, fontSize: '.84rem', lineHeight: 1.45 }}>
                    {r.notes}
                  </p>
                )}
              </div>
              {(r.files || []).length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '.35rem', paddingTop: '.55rem', borderTop: '1px solid var(--cd-slate-100)' }}>
                  {r.files.map((f) => (
                    <div key={f.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '.5rem' }}>
                      {f.web_page_url && (
                        <a href={f.web_page_url} target="_blank" rel="noreferrer" style={FILE_LINK_STYLE}>
                          {f.filename} (web page)
                          <span className="sr-only"> (opens in new tab)</span>
                        </a>
                      )}
                      {/* A web-only file's PDF is retired: the web page is the public document. */}
                      {!(f.web_only && f.web_page_url) && (
                        <a href={`/api/records/public/files/${f.id}/download`} target="_blank" rel="noreferrer" style={FILE_LINK_STYLE}>
                          {f.web_page_url ? 'Original file' : f.filename} ({formatSize(f.size_bytes)})
                          {f.web_page_url && <span className="sr-only"> of {f.filename}</span>}
                          <span className="sr-only"> (opens in new tab)</span>
                        </a>
                      )}
                      {f.archived && (
                        <span className="badge neutral">Archived<span className="sr-only"> document: {f.filename}</span></span>
                      )}
                      {!f.web_page_url && updatingIds.has(f.id) && (
                        <span className="muted" style={{ fontSize: '.82rem' }}>Accessible version being updated</span>
                      )}
                      <RequestAccessibleVersionButton
                        documentTitle={f.filename}
                        documentUrl={`/api/records/public/files/${f.id}/download`}
                        sourceType="record"
                        sourceId={f.id}
                      />
                    </div>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
        <Pagination
          page={pg.page}
          totalPages={pg.totalPages}
          totalItems={pg.totalItems}
          pageSize={pg.pageSize}
          onPageChange={pg.setPage}
          onPageSizeChange={pg.setPageSize}
        />
        </>
      )}
      <LoadMore list={list} noun="records" />
    </div>
  );
}

export function TransparencyPublicTab() {
  const { data, error, loading, reload } = usePublicResource('/api/public/performance', { fallback: 'Performance metrics are currently unavailable.' });

  if (loading) {
    return <div className="card"><LoadingSkeleton variant="table" label="Loading public performance dashboard…" /></div>;
  }
  if (!data) {
    return <div className="card"><LoadError message={error} onRetry={reload} /></div>;
  }

  const s = data.summary || {};
  const foia = s.foia || {};
  const compList = data.complaints_by_category || [];
  const permList = data.permits_by_type || [];
  const foiaList = data.foia_by_department || [];
  const maxCompDays = Math.max(1, ...compList.map((c) => Number(c.avg_resolution_days || 0)));
  const maxPermDays = Math.max(1, ...permList.map((p) => Number(p.avg_turnaround_days || 0)));

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div className="card" style={{ marginBottom: 0 }}>
        <div className="between" style={{ flexWrap: 'wrap', gap: '.65rem', marginBottom: '1rem' }}>
          <p className="muted" style={{ margin: 0 }}>
            Anonymized municipal response times, permitting turnaround, and FOIA fulfillment compliance.
          </p>
          <div className="actions">
            <a className="btn sm" href="/api/public/performance?download=1" download="dockethall-performance-metrics.json">
              Export Open Data (JSON)
            </a>
            <a className="btn sm primary" href="/api/public/performance.csv" download="dockethall-performance-metrics.csv">
              Export Open Data (CSV)
            </a>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 190px), 1fr))', gap: '.75rem' }}>
          <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
            <div className="muted" style={{ fontSize: '.8rem' }}>311 / Code Avg Resolution</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
              {s.complaints_avg_resolution_days != null ? `${s.complaints_avg_resolution_days} days` : '—'}
            </div>
          </div>
          <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
            <div className="muted" style={{ fontSize: '.8rem' }}>Permit Avg Turnaround</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
              {s.permits_avg_turnaround_days != null ? `${s.permits_avg_turnaround_days} days` : '—'}
            </div>
          </div>
          <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
            <div className="muted" style={{ fontSize: '.8rem' }}>FOIA On-Time Compliance</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
              {foia.compliance_rate_pct != null ? `${foia.compliance_rate_pct}%` : '—'}
            </div>
            <div className="muted" style={{ fontSize: '.78rem' }}>
              {foia.on_time_count || 0} of {foia.fulfilled_count || 0} fulfilled on time
            </div>
          </div>
          <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
            <div className="muted" style={{ fontSize: '.8rem' }}>FOIA Avg Fulfillment</div>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
              {foia.avg_fulfillment_days != null ? `${foia.avg_fulfillment_days} days` : '—'}
            </div>
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <h2 style={{ marginTop: 0 }}>311 &amp; Code Response Time by Category</h2>
        {!compList.length ? (
          <EmptyState>No resolved 311/code cases recorded yet.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="311 & Code Response Time by Category" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="311 & Code Response Time by Category">
            <thead>
              <tr><th scope="col">Category</th><th scope="col">Total Cases</th><th scope="col">Resolved</th><th scope="col">Avg Resolution Time</th></tr>
            </thead>
            <tbody>
              {compList.map((c) => (
                <tr key={c.category}>
                  <td><strong>{c.category}</strong></td>
                  <td>{c.total_cases}</td>
                  <td>{c.resolved_cases}</td>
                  <td style={{ minWidth: 180 }}>
                    {c.avg_resolution_days != null ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
                        <div style={{ flex: 1, height: 8, background: 'var(--cd-slate-200)', borderRadius: 4, overflow: 'hidden' }}>
                          <div style={{ width: `${Math.min(100, (c.avg_resolution_days / maxCompDays) * 100)}%`, height: '100%', background: 'var(--cd-primary)' }} />
                        </div>
                        <span style={{ fontSize: '.85rem', fontWeight: 600 }}>{c.avg_resolution_days}d</span>
                      </div>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <h2 style={{ marginTop: 0 }}>Permit Turnaround Times by Type</h2>
        {!permList.length ? (
          <EmptyState>No permit applications recorded yet.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Permit Turnaround Times by Type" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Permit Turnaround Times by Type">
            <thead>
              <tr><th scope="col">Permit Type</th><th scope="col">Applications</th><th scope="col">Approved / Issued</th><th scope="col">Avg Turnaround</th></tr>
            </thead>
            <tbody>
              {permList.map((p) => (
                <tr key={p.permit_type}>
                  <td><strong>{p.permit_type}</strong></td>
                  <td>{p.total_applications}</td>
                  <td>{p.issued_count}</td>
                  <td style={{ minWidth: 180 }}>
                    {p.avg_turnaround_days != null ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
                        <div style={{ flex: 1, height: 8, background: 'var(--cd-slate-200)', borderRadius: 4, overflow: 'hidden' }}>
                          <div style={{ width: `${Math.min(100, (p.avg_turnaround_days / maxPermDays) * 100)}%`, height: '100%', background: 'var(--cd-primary)' }} />
                        </div>
                        <span style={{ fontSize: '.85rem', fontWeight: 600 }}>{p.avg_turnaround_days}d</span>
                      </div>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <h2 style={{ marginTop: 0 }}>FOIA Fulfillment Compliance by Department</h2>
        {!foiaList.length ? (
          <EmptyState>No FOIA requests recorded yet.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="FOIA Fulfillment Compliance by Department" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="FOIA Fulfillment Compliance by Department">
            <thead>
              <tr><th scope="col">Department</th><th scope="col">Total Requests</th><th scope="col">Fulfilled</th><th scope="col">On-Time Rate</th><th scope="col">Avg Days</th></tr>
            </thead>
            <tbody>
              {foiaList.map((f) => (
                <tr key={f.department}>
                  <td><strong>{f.department}</strong></td>
                  <td>{f.total_requests}</td>
                  <td>{f.fulfilled_count}</td>
                  <td>{f.compliance_rate_pct != null ? <span className="badge final">{f.compliance_rate_pct}%</span> : '—'}</td>
                  <td>{f.avg_fulfillment_days != null ? `${f.avg_fulfillment_days}d` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>
    </div>
  );
}

