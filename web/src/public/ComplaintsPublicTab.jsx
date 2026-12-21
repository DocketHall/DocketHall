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


import React, { useCallback, useEffect, useRef, useState } from 'react';
import { formatDate } from '../core/api.js';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import Pagination, { usePagination } from '../core/Pagination.jsx';
import { COMPLAINT_STATUSES, ORDINANCE_PRESETS, StatusBadge } from '../modules/complaints/constants.jsx';

export default function ComplaintsPublicTab({ me, onRequireAuth, features = {}, initialItemId = '', onItemChange }) {
  const initialContact = loadKnownContact(me);
  const [subView, setSubView] = useState('log'); // 'log' | 'file' | '311'
  const [woForm, setWoForm] = useState({
    category: 'Pothole / Street',
    location: '',
    description: '',
    reporter_name: initialContact.name,
    reporter_email: initialContact.email,
    latitude: '',
    longitude: '',
  });
  const [woDone, setWoDone] = useState(null);
  const [woLookupNum, setWoLookupNum] = useState('');
  const [woLookupRes, setWoLookupRes] = useState(null);
  const [items, setItems] = useState([]);
  const pg = usePagination(items, 25);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState(null);
  const [trackErr, setTrackErr] = useState('');
  const [loading, setLoading] = useState(true);

  // Public complaint filing state
  const [isAnonymous, setIsAnonymous] = useState(false);
  const [isRealProperty, setIsRealProperty] = useState(true);
  const [complainantName, setComplainantName] = useState(() => initialContact.name);
  const [complainantEmail, setComplainantEmail] = useState(() => initialContact.email);
  const [woErr, setWoErr] = useState('');
  const [complainantPhone, setComplainantPhone] = useState(() => initialContact.phone);
  const [complainantAddress, setComplainantAddress] = useState(() => initialContact.address);

  useEffect(() => {
    if (me?.email) {
      const em = me.email.trim();
      setComplainantEmail((prev) => prev || em);
      setWoForm((f) => (f.reporter_email ? f : { ...f, reporter_email: em }));
    }
  }, [me?.email]);
  const [subjectProperty, setSubjectProperty] = useState('');
  const [subjectPerson, setSubjectPerson] = useState('');
  const [ordinance, setOrdinance] = useState('');
  const [dateObserved, setDateObserved] = useState('');
  const [conduct, setConduct] = useState('');
  const [compLat, setCompLat] = useState('');
  const [compLng, setCompLng] = useState('');
  const [files, setFiles] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [formMsg, setFormMsg] = useState({ text: '', isError: false });

  const logAbortRef = useRef(null);

  const loadLog = useCallback(() => {
    logAbortRef.current?.abort();
    const ctrl = new AbortController();
    logAbortRef.current = ctrl;
    setLoading(true);
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    const qs = params.toString();
    fetch(`/api/complaints/public-log${qs ? `?${qs}` : ''}`, { signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((d) => {
        if (!ctrl.signal.aborted) setItems(d.items || []);
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) setItems([]);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
  }, [q, statusFilter]);

  useEffect(() => {
    const t = setTimeout(() => loadLog(), q ? 150 : 0);
    return () => {
      clearTimeout(t);
      logAbortRef.current?.abort();
    };
  }, [loadLog, q]);

  useEffect(() => {
    if (!initialItemId) {
      setSelected(null);
      return;
    }
    const match = items.find((c) => c.complaint_number === initialItemId || String(c.id) === String(initialItemId));
    if (match) setSelected(match);
  }, [initialItemId, items]);

  async function handleFileComplaint(e) {
    e.preventDefault();
    setFormMsg({ text: '', isError: false });
    if (!conduct.trim()) {
      setFormMsg({ text: 'Please describe the specific conduct complained about.', isError: true });
      return;
    }
    if (!isAnonymous) {
      saveKnownContact({
        name: complainantName,
        email: complainantEmail,
        phone: complainantPhone,
        address: complainantAddress,
      });
    }
    setSubmitting(true);
    try {
      const r = await fetch('/api/complaints/public', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({
          intake_channel: isAnonymous ? 'anonymous' : 'written',
          is_anonymous: isAnonymous,
          is_real_property_complaint: isRealProperty,
          complainant_name: isAnonymous ? '' : complainantName,
          complainant_email: isAnonymous ? '' : complainantEmail,
          complainant_phone: isAnonymous ? '' : complainantPhone,
          complainant_address: isAnonymous ? '' : complainantAddress,
          subject_property_address: subjectProperty,
          subject_person_name: subjectPerson,
          ordinance_section: ordinance,
          date_observed: dateObserved,
          conduct_description: conduct,
          latitude: compLat !== '' ? Number(compLat) : null,
          longitude: compLng !== '' ? Number(compLng) : null,
        }),
      });
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to submit complaint');
      }
      const created = await r.json();
      for (const f of files) {
        const fd = new FormData();
        fd.append('file', f);
        fd.append('doc_category', 'evidence');
        fd.append('title', f.name);
        if (created.upload_token) fd.append('upload_token', created.upload_token);
        await fetch(`/api/complaints/${created.id}/documents`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'X-Requested-With': 'fetch' },
          body: fd,
        });
      }
      setFormMsg({
        text: `Complaint ${created.complaint_number} filed at no cost. Confidential complainant details are protected under applicable public-records law.`,
        isError: false,
      });
      setConduct('');
      setSubjectProperty('');
      setSubjectPerson('');
      setDateObserved('');
      setFiles([]);
      loadLog();
    } catch (err) {
      setFormMsg({ text: err.message || 'Failed to submit complaint', isError: true });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <p className="muted" style={{ margin: 0 }}>
          View the public Complaint Log Book or file a complaint at no cost without an account.
        </p>
        <div className="actions">
          <button type="button" aria-pressed={subView === 'log'} className={`btn sm${subView === 'log' ? ' primary' : ''}`} onClick={() => setSubView('log')}>
            Complaint Log Book
          </button>
          <button type="button" aria-pressed={subView === 'file'} className={`btn sm${subView === 'file' ? ' primary' : ''}`} onClick={() => setSubView('file')}>
            + File a Complaint (No Account Required)
          </button>
          {features.work_orders !== false && (
            <button type="button" aria-pressed={subView === '311'} className={`btn sm${subView === '311' ? ' primary' : ''}`} onClick={() => setSubView('311')}>
              + 311 Service Request
            </button>
          )}
        </div>
      </div>

      {features.work_orders !== false && subView === '311' ? (
        <form
          className="card"
          style={{ display: 'grid', gap: 10 }}
          onSubmit={async (e) => {
            e.preventDefault();
            setWoErr('');
            const payload = {
              ...woForm,
              latitude: woForm.latitude !== '' ? Number(woForm.latitude) : null,
              longitude: woForm.longitude !== '' ? Number(woForm.longitude) : null,
            };
            try {
              const r = await fetch('/api/complaints/work-orders/public', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                body: JSON.stringify(payload),
              });
              const data = await r.json().catch(() => ({}));
              if (!r.ok) {
                setWoErr(data.detail || 'Unable to submit 311 service request.');
                return;
              }
              setWoDone(data);
              setWoForm({ category: 'Pothole / Street', location: '', description: '', reporter_name: '', reporter_email: '', latitude: '', longitude: '' });
            } catch {
              setWoErr('Network error submitting 311 service request. Please try again.');
            }
          }}
        >
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Report a Public Works / 311 Issue</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.6rem' }}>
            <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: '#f8fafc', border: '1px solid #cbd5e1', fontSize: '.82rem' }}>
              <strong>311 Service Request:</strong> Potholes, streetlights, park or trail maintenance, and city infrastructure.
            </div>
            <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: '#f8fafc', border: '1px solid #cbd5e1', fontSize: '.82rem' }}>
              <strong>Formal Code Complaint:</strong> Zoning, property maintenance, nuisance, noise, or ordinance violations.
            </div>
          </div>
          {woErr && <div id="pub-311-err" className="error-msg" role="alert">{woErr}</div>}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 180px), 1fr))', gap: 10 }}>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-category">Category</label>
              <select id="pub-311-category" value={woForm.category} onChange={(e) => setWoForm((f) => ({ ...f, category: e.target.value }))}>
                <option value="Pothole / Street">Pothole / Street</option>
                <option value="Streetlight">Streetlight Outage</option>
                <option value="Water / Sewer">Water / Sewer</option>
                <option value="Snow / Brush">Snow / Brush</option>
                <option value="Parks / Facilities">Parks / Facilities</option>
                <option value="Other">Other</option>
              </select>
            </div>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-location">Location / Nearest Address</label>
              <input id="pub-311-location" placeholder="e.g. 123 Main St" value={woForm.location} onChange={(e) => setWoForm((f) => ({ ...f, location: e.target.value }))} />
            </div>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-name">Your Name (optional)</label>
              <input id="pub-311-name" autoComplete="name" placeholder="Your Name" value={woForm.reporter_name} onChange={(e) => setWoForm((f) => ({ ...f, reporter_name: e.target.value }))} />
            </div>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-email">Email (optional)</label>
              <input id="pub-311-email" type="email" autoComplete="email" placeholder="you@example.com" value={woForm.reporter_email} onChange={(e) => setWoForm((f) => ({ ...f, reporter_email: e.target.value }))} />
            </div>
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label htmlFor="pub-311-desc">Maintenance Issue Description *</label>
            <textarea id="pub-311-desc" required rows={3} aria-invalid={Boolean(woErr) || undefined} aria-describedby={woErr ? 'pub-311-err' : undefined} placeholder="Describe the maintenance issue..." value={woForm.description} onChange={(e) => setWoForm((f) => ({ ...f, description: e.target.value }))} />
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                if (!navigator.geolocation) {
                  setWoErr('Geolocation is not supported by your browser.');
                  return;
                }
                navigator.geolocation.getCurrentPosition(
                  (pos) => {
                    setWoForm((f) => ({
                      ...f,
                      latitude: pos.coords.latitude.toFixed(6),
                      longitude: pos.coords.longitude.toFixed(6),
                    }));
                  },
                  (err) => {
                    setWoErr(err?.message || 'Unable to access your GPS location.');
                  },
                );
              }}
            >
              Pin My GPS Location
            </button>
            <div className="field" style={{ margin: 0, maxWidth: 155 }}>
              <label htmlFor="pub-311-lat">Latitude (optional)</label>
              <input id="pub-311-lat" placeholder="e.g. 45.068000" value={woForm.latitude} onChange={(e) => setWoForm((f) => ({ ...f, latitude: e.target.value }))} />
            </div>
            <div className="field" style={{ margin: 0, maxWidth: 155 }}>
              <label htmlFor="pub-311-lng">Longitude (optional)</label>
              <input id="pub-311-lng" placeholder="e.g. -92.971000" value={woForm.longitude} onChange={(e) => setWoForm((f) => ({ ...f, longitude: e.target.value }))} />
            </div>
          </div>
          <div className="actions"><button type="submit" className="btn primary">Submit 311 Request</button></div>
          {woDone && (
            <div role="status" style={{ padding: '.6rem .8rem', background: '#dcfce7', borderRadius: 6, fontSize: '.9rem' }}>
              Submitted Work Order <strong>{woDone.work_order_number}</strong> ({woDone.category}).
            </div>
          )}
          <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '.65rem', display: 'flex', gap: '.5rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <div className="field" style={{ margin: 0, flex: '1 1 200px', minWidth: 0, maxWidth: '100%' }}>
              <label htmlFor="pub-311-track">Track 311 Work Order #</label>
              <input id="pub-311-track" placeholder="e.g. WO-2026-0001" value={woLookupNum} onChange={(e) => setWoLookupNum(e.target.value)} />
            </div>
            <button
              type="button"
              className="btn sm"
              onClick={async () => {
                if (!woLookupNum.trim()) return;
                const r = await fetch(`/api/complaints/work-orders/public-lookup?work_order_number=${encodeURIComponent(woLookupNum.trim())}`);
                setWoLookupRes(r.ok ? await r.json() : { error: 'Work order not found' });
              }}
            >
              Check 311 Status
            </button>
            {woLookupRes && (
              <span role="status" aria-live="polite" style={{ fontSize: '.88rem' }}>
                {woLookupRes.error ? woLookupRes.error : `${woLookupRes.work_order_number}: ${woLookupRes.status.replace('_', ' ')} (${woLookupRes.category}${woLookupRes.assigned_crew ? ` · ${woLookupRes.assigned_crew}` : ''})`}
              </span>
            )}
          </div>
        </form>
      ) : subView === 'file' ? (
        <form className="card" onSubmit={handleFileComplaint} style={{ display: 'grid', gap: 12 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <h2 style={{ margin: 0, fontSize: '1.1rem' }}>File a Complaint (No Fee)</h2>
            {!me && (
              <span className="muted" style={{ fontSize: 13 }}>
                Want to track your non-anonymous complaints later?{' '}
                <button type="button" className="link-btn" onClick={() => onRequireAuth('/app#my-complaints', false, 'Sign in or create an account to track your complaints.')}>
                  Sign in / Register
                </button>
              </span>
            )}
          </div>
          <fieldset style={{ background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: 8, padding: 12, margin: 0, display: 'grid', gap: 8 }}>
            <legend style={{ fontWeight: 700, padding: '0 .25rem' }}>Complainant Privacy &amp; Contact (Confidential — Never in Public Log)</legend>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={isAnonymous} onChange={(e) => setIsAnonymous(e.target.checked)} />
              <span>File anonymously (accepted at staff discretion)</span>
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={isRealProperty} onChange={(e) => setIsRealProperty(e.target.checked)} />
              <span>Complaint involves the use of real property (confidential complainant protection)</span>
            </label>
            {!isAnonymous && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 200px), 1fr))', gap: 10 }}>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Your Name (Private)</div>
                  <input className="input" autoComplete="name" value={complainantName} onChange={(e) => setComplainantName(e.target.value)} />
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Email (Private)</div>
                  <input className="input" type="email" autoComplete="email" value={complainantEmail} onChange={(e) => setComplainantEmail(e.target.value)} />
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Phone (Private)</div>
                  <input className="input" type="tel" autoComplete="tel" value={complainantPhone} onChange={(e) => setComplainantPhone(e.target.value)} />
                </label>
                <label>
                  <div className="muted" style={{ fontSize: 12 }}>Your Address (Private)</div>
                  <input className="input" autoComplete="street-address" value={complainantAddress} onChange={(e) => setComplainantAddress(e.target.value)} />
                </label>
              </div>
            )}
          </fieldset>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10 }}>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Property / Location Involved</div>
              <input className="input" value={subjectProperty} onChange={(e) => setSubjectProperty(e.target.value)} placeholder="e.g. 123 Main St" />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Person(s) Involved (if known)</div>
              <input className="input" value={subjectPerson} onChange={(e) => setSubjectPerson(e.target.value)} />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Ordinance Provision (if known)</div>
              <input className="input" list="pub-ord-presets" value={ordinance} onChange={(e) => setOrdinance(e.target.value)} />
              <datalist id="pub-ord-presets">
                {ORDINANCE_PRESETS.map((o) => <option key={o} value={o} />)}
              </datalist>
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Date Observed</div>
              <input className="input" type="date" value={dateObserved} onChange={(e) => setDateObserved(e.target.value)} />
            </label>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                if (!navigator.geolocation) {
                  setFormMsg({ text: 'Geolocation is not supported by your browser.', isError: true });
                  return;
                }
                navigator.geolocation.getCurrentPosition(
                  (pos) => {
                    setCompLat(pos.coords.latitude.toFixed(6));
                    setCompLng(pos.coords.longitude.toFixed(6));
                  },
                  (err) => {
                    setFormMsg({ text: err?.message || 'Unable to access your GPS location.', isError: true });
                  },
                );
              }}
            >
              Pin My GPS Location
            </button>
            <input aria-label="Complaint latitude (optional)" placeholder="Latitude (optional)" value={compLat} onChange={(e) => setCompLat(e.target.value)} style={{ width: 'min(100%, 175px)' }} />
            <input aria-label="Complaint longitude (optional)" placeholder="Longitude (optional)" value={compLng} onChange={(e) => setCompLng(e.target.value)} style={{ width: 'min(100%, 175px)' }} />
          </div>
          <label style={{ display: 'block', width: '100%' }}>
            <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>Specific Conduct Complained About *</div>
            <textarea
              rows={8}
              required
              aria-invalid={formMsg.isError || undefined}
              aria-describedby={formMsg.isError ? 'pub-complaint-msg' : undefined}
              style={{ width: '100%', minHeight: 180, boxSizing: 'border-box', resize: 'vertical' }}
              value={conduct}
              onChange={(e) => setConduct(e.target.value)}
              placeholder="Describe the conduct, location, and any prior personal contact attempts..."
            />
          </label>
          <label>
            <div className="muted" style={{ fontSize: 12 }}>Supporting Photos or Documents (optional)</div>
            <input type="file" multiple onChange={(e) => setFiles(Array.from(e.target.files || []))} />
          </label>
          {formMsg.text && <div id="pub-complaint-msg" className={formMsg.isError ? 'error-msg' : 'ok-msg'} role={formMsg.isError ? 'alert' : 'status'}>{formMsg.text}</div>}
          <div>
            <button type="submit" className="btn primary" disabled={submitting}>
              {submitting ? 'Submitting…' : 'Submit Complaint (No Fee)'}
            </button>
          </div>
        </form>
      ) : (
        <div className="card">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setTrackErr('');
              const num = (e.currentTarget.elements.trackNum?.value || '').trim();
              if (!num) return;
              try {
                const r = await fetch(`/api/complaints/public-lookup?number=${encodeURIComponent(num)}`);
                const d = await r.json().catch(() => ({}));
                if (!r.ok) throw new Error(d.detail || 'Complaint not found');
                setSelected(d);
              } catch (err) {
                setTrackErr(err.message || 'Complaint not found');
              }
            }}
            style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginBottom: '.85rem', paddingBottom: '.75rem', borderBottom: '1px solid #e5e7eb' }}
          >
            <strong style={{ fontSize: '.9rem' }}>Track by Number:</strong>
            <input name="trackNum" aria-label="Track complaint by number" aria-invalid={Boolean(trackErr) || undefined} aria-describedby={trackErr ? 'pub-track-err' : undefined} placeholder="e.g. COM-2026-0001" style={{ maxWidth: 200 }} />
            <button type="submit" className="btn sm">Look Up</button>
          </form>
          {trackErr && <div id="pub-track-err" className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>{trackErr}</div>}
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: '1rem' }}>
            <input aria-label="Search complaints" style={{ flex: '1 1 200px', minWidth: 0, maxWidth: '100%' }} placeholder="Search complaint #, property, ordinance, resolution…" value={q} onChange={(e) => setQ(e.target.value)} />
            <select aria-label="Filter complaints by status" style={{ maxWidth: '100%' }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              {COMPLAINT_STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </div>
          <div className={`split-detail-layout${selected ? '' : ' single'}`}>
            <div role="region" aria-label="Public complaint log" style={{ minWidth: 0 }}>
              {loading ? (
                <p className="muted" role="status">Loading complaint log…</p>
              ) : !items.length ? (
                <p className="muted" role="status">No complaints in the public log match your filters.</p>
              ) : (
                <>
                <div className="card-grid-auto">
                  {pg.pageItems.map((c) => {
                    const isSel = selected?.id === c.id;
                    return (
                      <article
                        key={c.id}
                        style={{
                          border: isSel ? '2px solid var(--cd-primary, #1e40af)' : '1px solid var(--cd-border, #e2e8f0)',
                          borderRadius: 12,
                          padding: '.95rem 1.05rem',
                          background: isSel ? '#eff6ff' : '#fff',
                          display: 'flex',
                          flexDirection: 'column',
                          justifyContent: 'space-between',
                          gap: '.5rem',
                          minWidth: 0,
                        }}
                      >
                        <div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.4rem', marginBottom: '.35rem' }}>
                            <button
                              type="button"
                              className="link-btn"
                              style={{ fontWeight: 700, fontSize: '.95rem', padding: 0 }}
                              aria-pressed={isSel}
                              onClick={() => {
                                setSelected(c);
                                onItemChange?.(c.complaint_number || String(c.id));
                              }}
                            >
                              {c.complaint_number}
                            </button>
                            <StatusBadge status={c.status} />
                          </div>
                          <div style={{ fontWeight: 600, fontSize: '.94rem', marginBottom: '.25rem', overflowWrap: 'anywhere' }}>
                            {c.subject_property_address || c.subject_person_name || '—'}
                          </div>
                          <div className="muted" style={{ fontSize: '.82rem', display: 'flex', flexWrap: 'wrap', gap: '.4rem' }}>
                            <span>Received {formatDate(c.created_at)}</span>
                            {c.ordinance_section && <span>· {c.ordinance_section}</span>}
                          </div>
                        </div>
                        <div style={{ fontSize: '.85rem', paddingTop: '.45rem', borderTop: '1px solid #f1f5f9', overflowWrap: 'anywhere' }}>
                          {c.final_resolution
                            ? `${c.final_resolution.slice(0, 90)}${c.final_resolution.length > 90 ? '…' : ''}`
                            : <span className="muted">Pending resolution</span>}
                        </div>
                      </article>
                    );
                  })}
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
            </div>
            {selected && (
              <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 12, display: 'grid', gap: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h2 style={{ margin: 0, fontSize: '1.1rem' }}>{selected.complaint_number}</h2>
                  <button type="button" className="btn sm" onClick={() => { setSelected(null); onItemChange?.(''); }}>Close</button>
                </div>
                <div><StatusBadge status={selected.status} /></div>
                <div><strong>Property:</strong> {selected.subject_property_address || '—'}</div>
                <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
                <div><strong>Conduct:</strong> {selected.conduct_description}</div>
                {selected.investigation_report && (
                  <div style={{ background: '#f8fafc', padding: 8, borderRadius: 6 }}>
                    <strong>Investigation Report:</strong> {selected.investigation_report}
                  </div>
                )}
                {selected.final_resolution && (
                  <div style={{ background: '#f0fdf4', padding: 8, borderRadius: 6 }}>
                    <strong>Final Resolution:</strong> {selected.final_resolution}
                  </div>
                )}
                {(selected.messages || []).length > 0 && (
                  <div>
                    <strong>Updates:</strong>
                    <div style={{ display: 'grid', gap: 6, marginTop: 4 }}>
                      {selected.messages.map((m) => (
                        <div key={m.id} style={{ background: '#f8fafc', padding: 8, borderRadius: 6, fontSize: 13 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                            <strong>{m.sender_username || 'City Staff'}</strong>
                            <span className="muted" style={{ fontSize: 11 }}>{formatDate(m.created_at)}</span>
                          </div>
                          <div>{m.body}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {(selected.documents || []).length > 0 && (
                  <div>
                    <strong>Public Documents:</strong>
                    <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                      {selected.documents.map((d) => (
                        <li key={d.id}>
                          <a href={`/api/complaints/documents/${d.id}/download`} target="_blank" rel="noreferrer">{d.filename}<span className="sr-only"> (opens in new tab)</span></a>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

