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
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import { usePageTitle } from '../core/pageTitle.js';
import { useViewFocus } from '../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';
import { formatDate } from '../core/api.js';
import LoadingSkeleton from '../core/LoadingSkeleton.jsx';
import EmptyState from '../core/EmptyState.jsx';
import { formatStatusLabel } from '../core/StatusBadge.jsx';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import Pagination, { usePagination } from '../core/Pagination.jsx';
import { COMPLAINT_STATUSES, ComplaintStatusBadge } from '../modules/complaints/constants.jsx';
import { AttachmentRetry, EvidencePrivacy, uploadEvidence } from '../modules/complaints/EvidenceUpload.jsx';
import { useOrdinancePresets } from '../modules/complaints/useOrdinancePresets.js';
import LoadError from '../core/LoadError.jsx';
import { LoadMore } from '../modules/records/shared/ListStatus.jsx';
import { publicFetch } from '../modules/records/shared/publicFetch.js';
import { usePagedList } from '../modules/records/shared/usePagedList.js';

const LOG_PAGE_SIZE = 100;

// /complaints/report and /complaints/request are the two forms; anything else names a complaint.
const VIEW_OF_SLUG = { report: 'file', request: '311' };

export default function ComplaintsPublicTab({ me, onRequireAuth, features = {}, initialItemId = '', onItemChange }) {
  const initialContact = loadKnownContact(me);
  const presets = useOrdinancePresets();
  const [subView, setSubView] = useState(VIEW_OF_SLUG[initialItemId] || 'log'); // 'log' | 'file' | '311'
  useEffect(() => { setSubView(VIEW_OF_SLUG[initialItemId] || 'log'); }, [initialItemId]);
  const recordSlug = VIEW_OF_SLUG[initialItemId] ? '' : initialItemId;
  const showView = (view, slug) => {
    setSubView(view);
    onItemChange?.(slug);
  };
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
  const [woSubmitting, setWoSubmitting] = useState(false);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState(null);
  const [trackErr, setTrackErr] = useState('');

  // Public complaint filing state
  const [isAnonymous, setIsAnonymous] = useState(false);
  const [isRealProperty, setIsRealProperty] = useState(true);
  const [complainantName, setComplainantName] = useState(() => initialContact.name);
  const [complainantEmail, setComplainantEmail] = useState(() => initialContact.email);
  const [woErr, setWoErr] = useState(null);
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
  const [filesConfidential, setFilesConfidential] = useState(false);
  const [fileInputKey, setFileInputKey] = useState(0);
  // A complaint that is filed but still missing attachments: { complaint, failed, files }
  const [pending, setPending] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formMsg, setFormMsg] = useState({ text: '', isError: false });

  const loadPage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const d = await publicFetch(`/api/complaints/public-log${qs ? `?${qs}` : ''}`, { fallback: 'The complaint log could not be loaded.' });
    return d.items || [];
  }, [q, statusFilter]);
  const log = usePagedList(loadPage, { pageSize: LOG_PAGE_SIZE, delay: q ? 150 : 0 });
  const { items } = log;
  const pg = usePagination(items, 25);

  const detailHeadingRef = useViewFocus(selected?.id);
  usePageTitle(selected?.complaint_number);
  useResultAnnouncement(`${q}|${statusFilter}`, log.loading ? null : countFound(items.length, 'complaint'));
  const selectedKey = selected ? [selected.complaint_number, String(selected.id)] : null;
  const isOpen = Boolean(selectedKey?.includes(String(recordSlug)));
  useEffect(() => {
    if (!recordSlug) setSelected(null);
  }, [recordSlug]);

  useEffect(() => {
    if (!recordSlug || isOpen) return undefined;
    const match = items.find((c) => c.complaint_number === recordSlug || String(c.id) === String(recordSlug));
    if (match) {
      setSelected(match);
      return undefined;
    }
    if (!log.loaded || /^\d+$/.test(String(recordSlug))) return undefined;
    // Linked complaints can be older than the entries loaded so far.
    let active = true;
    publicFetch(`/api/complaints/public-lookup?number=${encodeURIComponent(recordSlug)}`, { fallback: 'Complaint not found' })
      .then((d) => { if (active) setSelected(d); })
      .catch((err) => { if (active) setTrackErr(err.message); });
    return () => { active = false; };
  }, [recordSlug, isOpen, items, log.loaded]);

  function finishFiling(created) {
    setPending(null);
    setFormMsg({
      text: `Complaint ${created.complaint_number} filed at no cost. Confidential complainant details are protected under applicable public-records law.`,
      isError: false,
    });
    setConduct('');
    setSubjectProperty('');
    setSubjectPerson('');
    setOrdinance('');
    setDateObserved('');
    setCompLat('');
    setCompLng('');
    setFiles([]);
    setFilesConfidential(false);
    setFileInputKey((k) => k + 1);
    log.reload();
  }

  async function attachFiles(created, list) {
    const failed = await uploadEvidence(created, list, filesConfidential);
    if (failed.length) setPending({ complaint: created, failed, files: failed.map((x) => x.file) });
    else finishFiling(created);
  }

  async function retryAttachments() {
    setSubmitting(true);
    try {
      await attachFiles(pending.complaint, pending.files);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleFileComplaint(e) {
    e.preventDefault();
    if (submitting) return;
    setFormMsg({ text: '', isError: false });
    if (!conduct.trim()) {
      const text = 'Please describe the specific conduct complained about.';
      setFormMsg({ text, isError: true, error: { message: text, detail: [{ loc: ['body', 'conduct_description'], msg: text }] } });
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
      const created = await publicFetch('/api/complaints/public', {
        fallback: 'Failed to submit complaint',
        body: {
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
        },
      });
      await attachFiles(created, files);
    } catch (err) {
      setFormMsg({ text: err.message || 'Failed to submit complaint', isError: true, error: err });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <p className="muted" style={{ margin: 0 }}>
          Ask the city to fix something, or report a possible code violation. Both are free and need no account.
        </p>
        <div className="actions">
          {features.work_orders !== false && (
            <button type="button" aria-pressed={subView === '311'} className={`category-chip${subView === '311' ? ' active' : ''}`} onClick={() => showView('311', 'request')}>
              Request a City Service (311)
            </button>
          )}
          <button type="button" aria-pressed={subView === 'file'} className={`category-chip${subView === 'file' ? ' active' : ''}`} onClick={() => showView('file', 'report')}>
            File a Code Complaint
          </button>
          <button type="button" aria-pressed={subView === 'log'} className={`category-chip${subView === 'log' ? ' active' : ''}`} onClick={() => showView('log', '')}>
            Complaint Log Book
          </button>
        </div>
      </div>

      {features.work_orders !== false && subView === '311' ? (
        <form
          className="card"
          style={{ display: 'grid', gap: 10 }}
          onSubmit={async (e) => {
            e.preventDefault();
            if (woSubmitting) return;
            setWoErr(null);
            setWoSubmitting(true);
            const payload = {
              ...woForm,
              latitude: woForm.latitude !== '' ? Number(woForm.latitude) : null,
              longitude: woForm.longitude !== '' ? Number(woForm.longitude) : null,
            };
            try {
              setWoDone(await publicFetch('/api/complaints/work-orders/public', {
                body: payload,
                fallback: 'Unable to submit 311 service request.',
              }));
              setWoForm({ category: 'Pothole / Street', location: '', description: '', reporter_name: '', reporter_email: '', latitude: '', longitude: '' });
            } catch (err) {
              setWoErr(err);
            } finally {
              setWoSubmitting(false);
            }
          }}
        >
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Request a City Service (311)</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.6rem' }}>
            <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-300)', fontSize: '.82rem' }}>
              <strong>City Service (311):</strong> Potholes, streetlights, park or trail maintenance, and city infrastructure.
            </div>
            <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-300)', fontSize: '.82rem' }}>
              <strong>Code Complaint:</strong> Zoning, property maintenance, nuisance, noise, or ordinance violations.
            </div>
          </div>
          <FormError
            error={woErr}
            fields={{ description: 'pub-311-desc', reporter_email: 'pub-311-email', reporter_name: 'pub-311-name', location: 'pub-311-location', latitude: 'pub-311-lat', longitude: 'pub-311-lng' }}
          />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 180px), 1fr))', gap: 10 }}>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-category">Category</label>
              <select id="pub-311-category" value={woForm.category} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, category: value })); }}>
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
              <input id="pub-311-location" placeholder="e.g. 123 Main St" value={woForm.location} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, location: value })); }} />
            </div>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-name">Your Name (optional)</label>
              <input id="pub-311-name" autoComplete="name" placeholder="Your Name" value={woForm.reporter_name} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, reporter_name: value })); }} />
            </div>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="pub-311-email">Email (optional)</label>
              <input id="pub-311-email" type="email" autoComplete="email" placeholder="you@example.com" value={woForm.reporter_email} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, reporter_email: value })); }} />
            </div>
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label htmlFor="pub-311-desc">Maintenance Issue Description *</label>
            <textarea id="pub-311-desc" required rows={3} placeholder="Describe the maintenance issue..." value={woForm.description} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, description: value })); }} />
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
              <input id="pub-311-lat" placeholder="e.g. 45.068000" value={woForm.latitude} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, latitude: value })); }} />
            </div>
            <div className="field" style={{ margin: 0, maxWidth: 155 }}>
              <label htmlFor="pub-311-lng">Longitude (optional)</label>
              <input id="pub-311-lng" placeholder="e.g. -92.971000" value={woForm.longitude} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, longitude: value })); }} />
            </div>
          </div>
          <div className="actions"><BusyButton type="submit" className="btn primary" busy={woSubmitting}>{woSubmitting ? 'Submitting…' : 'Submit 311 Request'}</BusyButton></div>
          {woDone && (
            <div role="status" style={{ padding: '.6rem .8rem', background: 'var(--cd-green-100)', borderRadius: 6, fontSize: '.9rem' }}>
              Submitted Work Order <strong>{woDone.work_order_number}</strong> ({woDone.category}).
            </div>
          )}
          <div style={{ borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.65rem', display: 'flex', gap: '.5rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <div className="field" style={{ margin: 0, flex: '1 1 200px', minWidth: 0, maxWidth: '100%' }}>
              <label htmlFor="pub-311-track">Track 311 Work Order #</label>
              <input id="pub-311-track" placeholder="e.g. WO-2026-0001" value={woLookupNum} onChange={(e) => setWoLookupNum(e.target.value)} />
            </div>
            <button
              type="button"
              className="btn sm"
              onClick={async () => {
                if (!woLookupNum.trim()) return;
                try {
                  setWoLookupRes(await publicFetch(
                    `/api/complaints/work-orders/public-lookup?work_order_number=${encodeURIComponent(woLookupNum.trim())}`,
                    { fallback: 'The status could not be checked. Please try again.' },
                  ));
                } catch (err) {
                  setWoLookupRes({ error: err.message });
                }
              }}
            >
              Check 311 Status
            </button>
            <span role="status" style={{ fontSize: '.88rem' }}>
              {woLookupRes && (woLookupRes.error ? woLookupRes.error : `${woLookupRes.work_order_number}: ${formatStatusLabel(woLookupRes.status)} (${woLookupRes.category}${woLookupRes.assigned_crew ? ` · ${woLookupRes.assigned_crew}` : ''})`)}
            </span>
          </div>
        </form>
      ) : subView === 'file' && pending ? (
        <AttachmentRetry
          complaint={pending.complaint}
          failed={pending.failed}
          busy={submitting}
          onRetry={retryAttachments}
          onReplace={(list) => setPending((p) => ({ ...p, files: list.length ? list : p.failed.map((x) => x.file) }))}
          onFinish={() => finishFiling(pending.complaint)}
        />
      ) : subView === 'file' ? (
        <form className="card" onSubmit={handleFileComplaint} style={{ display: 'grid', gap: 12 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <h2 style={{ margin: 0, fontSize: '1.1rem' }}>File a Code Complaint</h2>
            {!me && (
              <span className="muted" style={{ fontSize: 13 }}>
                Want to follow this later in My Reports?{' '}
                <button type="button" className="link-btn" onClick={() => onRequireAuth('/app#my-complaints', false, 'Sign in or create an account to track your reports.')}>
                  Sign in / Register
                </button>
              </span>
            )}
          </div>
          <fieldset style={{ background: 'var(--cd-blue-50)', border: '1px solid var(--cd-blue-200)', borderRadius: 8, padding: 12, margin: 0, display: 'grid', gap: 8 }}>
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
                  <input id="pub-complaint-email" className="input" type="email" autoComplete="email" value={complainantEmail} onChange={(e) => setComplainantEmail(e.target.value)} />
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
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 200px), 1fr))', gap: 10 }}>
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
                {presets.map((o) => <option key={o} value={o} />)}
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
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Latitude (optional)</div>
              <input id="pub-complaint-lat" value={compLat} onChange={(e) => setCompLat(e.target.value)} style={{ width: 'min(100%, 175px)' }} />
            </label>
            <label>
              <div className="muted" style={{ fontSize: 12 }}>Longitude (optional)</div>
              <input id="pub-complaint-lng" value={compLng} onChange={(e) => setCompLng(e.target.value)} style={{ width: 'min(100%, 175px)' }} />
            </label>
          </div>
          <label style={{ display: 'block', width: '100%' }}>
            <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>Specific Conduct Complained About *</div>
            <textarea
              id="pub-complaint-conduct"
              rows={8}
              required
              style={{ width: '100%', minHeight: 180, boxSizing: 'border-box', resize: 'vertical' }}
              value={conduct}
              onChange={(e) => setConduct(e.target.value)}
              placeholder="Describe the conduct, location, and any prior personal contact attempts..."
            />
          </label>
          <label>
            <div className="muted" style={{ fontSize: 12 }}>Supporting Photos or Documents (optional)</div>
            <input key={fileInputKey} type="file" multiple aria-describedby="pub-evidence-notice" onChange={(e) => setFiles(Array.from(e.target.files || []))} />
          </label>
          <EvidencePrivacy id="pub-evidence-notice" confidential={filesConfidential} onChange={setFilesConfidential} />
          <FormError
            error={formMsg.isError ? (formMsg.error || formMsg.text) : null}
            fields={{ conduct_description: 'pub-complaint-conduct', complainant_email: 'pub-complaint-email', latitude: 'pub-complaint-lat', longitude: 'pub-complaint-lng' }}
          />
          {formMsg.text && !formMsg.isError && <div className="ok-msg" role="status">{formMsg.text}</div>}
          <div>
            <BusyButton type="submit" className="btn primary" busy={submitting}>
              {submitting ? 'Submitting…' : 'Submit Complaint (No Fee)'}
            </BusyButton>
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
                const d = await publicFetch(`/api/complaints/public-lookup?number=${encodeURIComponent(num)}`, { fallback: 'Complaint not found' });
                setSelected(d);
                onItemChange?.(d.complaint_number);
              } catch (err) {
                setTrackErr(err.message || 'Complaint not found');
              }
            }}
            style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginBottom: '.85rem', paddingBottom: '.75rem', borderBottom: '1px solid var(--cd-gray-200)' }}
          >
            <label htmlFor="pub-track-num" style={{ fontSize: '.9rem', fontWeight: 700, margin: 0 }}>Track complaint by number</label>
            <input id="pub-track-num" name="trackNum" aria-invalid={Boolean(trackErr) || undefined} aria-describedby={trackErr ? 'pub-track-err' : undefined} placeholder="e.g. CMP-2026-0001" style={{ maxWidth: 200 }} />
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
              {log.error && <LoadError message={log.error} onRetry={log.reload} />}
              {log.loading && !items.length ? (
                <LoadingSkeleton variant="table" label="Loading complaint log…" />
              ) : !items.length ? !log.error && (
                <EmptyState role="status">No complaints in the public log match your filters.</EmptyState>
              ) : (
                <>
                <div className="card-grid-auto">
                  {pg.pageItems.map((c) => {
                    const isSel = selected?.id === c.id;
                    return (
                      <article
                        key={c.id}
                        style={{
                          border: isSel ? '2px solid var(--cd-primary)' : '1px solid var(--cd-border)',
                          borderRadius: 12,
                          padding: '.95rem 1.05rem',
                          background: isSel ? 'var(--cd-blue-50)' : 'var(--cd-white)',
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
                              data-focus-key={`complaint-${c.id}`}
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
                            <ComplaintStatusBadge status={c.status} />
                          </div>
                          <div style={{ fontWeight: 600, fontSize: '.94rem', marginBottom: '.25rem', overflowWrap: 'anywhere' }}>
                            {c.subject_property_address || c.subject_person_name || '—'}
                          </div>
                          <div className="muted" style={{ fontSize: '.82rem', display: 'flex', flexWrap: 'wrap', gap: '.4rem' }}>
                            <span>Received {formatDate(c.created_at)}</span>
                            {c.ordinance_section && <span>· {c.ordinance_section}</span>}
                          </div>
                        </div>
                        <div style={{ fontSize: '.85rem', paddingTop: '.45rem', borderTop: '1px solid var(--cd-slate-100)', overflowWrap: 'anywhere' }}>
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
                <LoadMore list={log} noun="complaints" />
                </>
              )}
            </div>
            {selected && (
              <div style={{ border: '1px solid var(--cd-gray-200)', borderRadius: 8, padding: 12, display: 'grid', gap: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h2 ref={detailHeadingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1.1rem' }}>{selected.complaint_number}</h2>
                  <button type="button" className="btn sm" onClick={() => { setSelected(null); onItemChange?.(''); }}>Close</button>
                </div>
                <div><ComplaintStatusBadge status={selected.status} /></div>
                <div><strong>Property:</strong> {selected.subject_property_address || '—'}</div>
                <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
                <div><strong>Conduct:</strong> {selected.conduct_description}</div>
                {selected.investigation_report && (
                  <div style={{ background: 'var(--cd-slate-50)', padding: 8, borderRadius: 6 }}>
                    <strong>Investigation Report:</strong> {selected.investigation_report}
                  </div>
                )}
                {selected.final_resolution && (
                  <div style={{ background: 'var(--cd-green-50)', padding: 8, borderRadius: 6 }}>
                    <strong>Final Resolution:</strong> {selected.final_resolution}
                  </div>
                )}
                {(selected.messages || []).length > 0 && (
                  <div>
                    <strong>Updates:</strong>
                    <div style={{ display: 'grid', gap: 6, marginTop: 4 }}>
                      {selected.messages.map((m) => (
                        <div key={m.id} style={{ background: 'var(--cd-slate-50)', padding: 8, borderRadius: 6, fontSize: 13 }}>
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
                          <a href={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`} target="_blank" rel="noreferrer">{d.filename}<span className="sr-only"> (opens in new tab)</span></a>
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

