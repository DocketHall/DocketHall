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

export default function ComplaintsPublicTab({ me, onRequireAuth, features = {}, initialItemId = '', onItemChange }) {
  const initialContact = loadKnownContact(me);
  const presets = useOrdinancePresets();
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
  const isOpen = Boolean(selectedKey?.includes(String(initialItemId)));
  useEffect(() => {
    if (!initialItemId) setSelected(null);
  }, [initialItemId]);

  useEffect(() => {
    if (!initialItemId || isOpen) return undefined;
    const match = items.find((c) => c.complaint_number === initialItemId || String(c.id) === String(initialItemId));
    if (match) {
      setSelected(match);
      return undefined;
    }
    if (!log.loaded || /^\d+$/.test(String(initialItemId))) return undefined;
    // Linked complaints can be older than the entries loaded so far.
    let active = true;
    publicFetch(`/api/complaints/public-lookup?number=${encodeURIComponent(initialItemId)}`, { fallback: 'Complaint not found' })
      .then((d) => { if (active) setSelected(d); })
      .catch((err) => { if (active) setTrackErr(err.message); });
    return () => { active = false; };
  }, [initialItemId, isOpen, items, log.loaded]);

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
    <div className="u-display-flex u-flex-direction-column u-gap-1rem">
      <div className="card u-display-flex u-justify-content-space-between u-align-items-center u-flex-wrap-wrap u-gap-10px">
        <p className="muted u-margin-0">
          Ask the city to fix something, or report a possible code violation. Both are free and need no account.
        </p>
        <div className="actions">
          {features.work_orders !== false && (
            <button type="button" aria-pressed={subView === '311'} className={`category-chip${subView === '311' ? ' active' : ''}`} onClick={() => setSubView('311')}>
              Request a City Service (311)
            </button>
          )}
          <button type="button" aria-pressed={subView === 'file'} className={`category-chip${subView === 'file' ? ' active' : ''}`} onClick={() => setSubView('file')}>
            File a Code Complaint
          </button>
          <button type="button" aria-pressed={subView === 'log'} className={`category-chip${subView === 'log' ? ' active' : ''}`} onClick={() => setSubView('log')}>
            Complaint Log Book
          </button>
        </div>
      </div>

      {features.work_orders !== false && subView === '311' ? (
        <form
          className="card u-display-grid u-gap-10px"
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
          <h2 className="u-margin-0 u-font-size-1p1rem">Request a City Service (311)</h2>
          <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-240px-1fr u-gap-0p6rem">
            <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: 'var(--c-slate-50)', border: '1px solid var(--c-slate-300)', fontSize: '.82rem' }}>
              <strong>City Service (311):</strong> Potholes, streetlights, park or trail maintenance, and city infrastructure.
            </div>
            <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: 'var(--c-slate-50)', border: '1px solid var(--c-slate-300)', fontSize: '.82rem' }}>
              <strong>Code Complaint:</strong> Zoning, property maintenance, nuisance, noise, or ordinance violations.
            </div>
          </div>
          <FormError
            error={woErr}
            fields={{ description: 'pub-311-desc', reporter_email: 'pub-311-email', reporter_name: 'pub-311-name', location: 'pub-311-location', latitude: 'pub-311-lat', longitude: 'pub-311-lng' }}
          />
          <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-180px-1fr u-gap-10px">
            <div className="field u-margin-0">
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
            <div className="field u-margin-0">
              <label htmlFor="pub-311-location">Location / Nearest Address</label>
              <input id="pub-311-location" placeholder="e.g. 123 Main St" value={woForm.location} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, location: value })); }} />
            </div>
            <div className="field u-margin-0">
              <label htmlFor="pub-311-name">Your Name (optional)</label>
              <input id="pub-311-name" autoComplete="name" placeholder="Your Name" value={woForm.reporter_name} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, reporter_name: value })); }} />
            </div>
            <div className="field u-margin-0">
              <label htmlFor="pub-311-email">Email (optional)</label>
              <input id="pub-311-email" type="email" autoComplete="email" placeholder="you@example.com" value={woForm.reporter_email} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, reporter_email: value })); }} />
            </div>
          </div>
          <div className="field u-margin-0">
            <label htmlFor="pub-311-desc">Maintenance Issue Description *</label>
            <textarea id="pub-311-desc" required rows={3} placeholder="Describe the maintenance issue..." value={woForm.description} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, description: value })); }} />
          </div>
          <div className="u-display-flex u-gap-10px u-flex-wrap-wrap u-align-items-flex-end">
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
            <div className="field u-margin-0 u-max-width-155px">
              <label htmlFor="pub-311-lat">Latitude (optional)</label>
              <input id="pub-311-lat" placeholder="e.g. 45.068000" value={woForm.latitude} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, latitude: value })); }} />
            </div>
            <div className="field u-margin-0 u-max-width-155px">
              <label htmlFor="pub-311-lng">Longitude (optional)</label>
              <input id="pub-311-lng" placeholder="e.g. -92.971000" value={woForm.longitude} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, longitude: value })); }} />
            </div>
          </div>
          <div className="actions"><BusyButton type="submit" className="btn primary" busy={woSubmitting}>{woSubmitting ? 'Submitting…' : 'Submit 311 Request'}</BusyButton></div>
          {woDone && (
            <div role="status" className="u-padding-0p6rem-0p8rem u-background-green-100 u-border-radius-6px u-font-size-0p9rem">
              Submitted Work Order <strong>{woDone.work_order_number}</strong> ({woDone.category}).
            </div>
          )}
          <div className="u-border-top-1px-solid-slate-200 u-padding-top-0p65rem u-display-flex u-gap-0p5rem u-align-items-flex-end u-flex-wrap-wrap">
            <div className="field u-margin-0 u-flex-1-1-200px u-min-width-0 u-max-width-100pct">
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
            <span role="status" className="u-font-size-0p88rem">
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
        <form className="card u-display-grid u-gap-12px" onSubmit={handleFileComplaint}>
          <div className="u-display-flex u-justify-content-space-between u-align-items-center u-flex-wrap-wrap u-gap-8px">
            <h2 className="u-margin-0 u-font-size-1p1rem">File a Code Complaint</h2>
            {!me && (
              <span className="muted u-font-size-13px">
                Want to follow this later in My Reports?{' '}
                <button type="button" className="link-btn" onClick={() => onRequireAuth('/app#my-complaints', false, 'Sign in or create an account to track your reports.')}>
                  Sign in / Register
                </button>
              </span>
            )}
          </div>
          <fieldset className="u-background-blue-50 u-border-1px-solid-blue-200 u-border-radius-8px u-padding-12px u-margin-0 u-display-grid u-gap-8px">
            <legend className="u-font-weight-700 u-padding-0-0p25rem">Complainant Privacy &amp; Contact (Confidential — Never in Public Log)</legend>
            <label className="u-display-flex u-align-items-center u-gap-8px u-cursor-pointer">
              <input type="checkbox" className="u-width-auto u-flex-shrink-0" checked={isAnonymous} onChange={(e) => setIsAnonymous(e.target.checked)} />
              <span>File anonymously (accepted at staff discretion)</span>
            </label>
            <label className="u-display-flex u-align-items-center u-gap-8px u-cursor-pointer">
              <input type="checkbox" className="u-width-auto u-flex-shrink-0" checked={isRealProperty} onChange={(e) => setIsRealProperty(e.target.checked)} />
              <span>Complaint involves the use of real property (confidential complainant protection)</span>
            </label>
            {!isAnonymous && (
              <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-200px-1fr u-gap-10px">
                <label>
                  <div className="muted u-font-size-12px">Your Name (Private)</div>
                  <input className="input" autoComplete="name" value={complainantName} onChange={(e) => setComplainantName(e.target.value)} />
                </label>
                <label>
                  <div className="muted u-font-size-12px">Email (Private)</div>
                  <input id="pub-complaint-email" className="input" type="email" autoComplete="email" value={complainantEmail} onChange={(e) => setComplainantEmail(e.target.value)} />
                </label>
                <label>
                  <div className="muted u-font-size-12px">Phone (Private)</div>
                  <input className="input" type="tel" autoComplete="tel" value={complainantPhone} onChange={(e) => setComplainantPhone(e.target.value)} />
                </label>
                <label>
                  <div className="muted u-font-size-12px">Your Address (Private)</div>
                  <input className="input" autoComplete="street-address" value={complainantAddress} onChange={(e) => setComplainantAddress(e.target.value)} />
                </label>
              </div>
            )}
          </fieldset>
          <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-200px-1fr u-gap-10px">
            <label>
              <div className="muted u-font-size-12px">Property / Location Involved</div>
              <input className="input" value={subjectProperty} onChange={(e) => setSubjectProperty(e.target.value)} placeholder="e.g. 123 Main St" />
            </label>
            <label>
              <div className="muted u-font-size-12px">Person(s) Involved (if known)</div>
              <input className="input" value={subjectPerson} onChange={(e) => setSubjectPerson(e.target.value)} />
            </label>
            <label>
              <div className="muted u-font-size-12px">Ordinance Provision (if known)</div>
              <input className="input" list="pub-ord-presets" value={ordinance} onChange={(e) => setOrdinance(e.target.value)} />
              <datalist id="pub-ord-presets">
                {presets.map((o) => <option key={o} value={o} />)}
              </datalist>
            </label>
            <label>
              <div className="muted u-font-size-12px">Date Observed</div>
              <input className="input" type="date" value={dateObserved} onChange={(e) => setDateObserved(e.target.value)} />
            </label>
          </div>
          <div className="u-display-flex u-gap-8px u-flex-wrap-wrap u-align-items-center">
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
              <div className="muted u-font-size-12px">Latitude (optional)</div>
              <input id="pub-complaint-lat" value={compLat} onChange={(e) => setCompLat(e.target.value)} className="u-width-min-100pct-175px" />
            </label>
            <label>
              <div className="muted u-font-size-12px">Longitude (optional)</div>
              <input id="pub-complaint-lng" value={compLng} onChange={(e) => setCompLng(e.target.value)} className="u-width-min-100pct-175px" />
            </label>
          </div>
          <label className="u-display-block u-width-100pct">
            <div className="muted u-font-size-12px u-margin-bottom-4px">Specific Conduct Complained About *</div>
            <textarea
              id="pub-complaint-conduct"
              rows={8}
              required
              className="u-width-100pct u-min-height-180px u-box-sizing-border-box u-resize-vertical"
              value={conduct}
              onChange={(e) => setConduct(e.target.value)}
              placeholder="Describe the conduct, location, and any prior personal contact attempts..."
            />
          </label>
          <label>
            <div className="muted u-font-size-12px">Supporting Photos or Documents (optional)</div>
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
            className="u-display-flex u-gap-8px u-flex-wrap-wrap u-align-items-center u-margin-bottom-0p85rem u-padding-bottom-0p75rem u-border-bottom-1px-solid-gray-200"
          >
            <label htmlFor="pub-track-num" className="u-font-size-0p9rem u-font-weight-700 u-margin-0">Track complaint by number</label>
            <input id="pub-track-num" name="trackNum" aria-invalid={Boolean(trackErr) || undefined} aria-describedby={trackErr ? 'pub-track-err' : undefined} placeholder="e.g. CMP-2026-0001" className="u-max-width-200px" />
            <button type="submit" className="btn sm">Look Up</button>
          </form>
          {trackErr && <div id="pub-track-err" className="error-msg u-margin-bottom-0p75rem" role="alert">{trackErr}</div>}
          <div className="u-display-flex u-gap-10px u-flex-wrap-wrap u-margin-bottom-1rem">
            <input aria-label="Search complaints" className="u-flex-1-1-200px u-min-width-0 u-max-width-100pct" placeholder="Search complaint #, property, ordinance, resolution…" value={q} onChange={(e) => setQ(e.target.value)} />
            <select aria-label="Filter complaints by status" className="u-max-width-100pct" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              {COMPLAINT_STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </div>
          <div className={`split-detail-layout${selected ? '' : ' single'}`}>
            <div role="region" aria-label="Public complaint log" className="u-min-width-0">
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
                        className="u-padding-0p95rem-1p05rem u-display-flex u-flex-direction-column u-justify-content-space-between u-gap-0p5rem u-min-width-0" style={{ border: isSel ? '2px solid var(--cd-primary, #1e40af)' : '1px solid var(--cd-border, #e2e8f0)', borderRadius: 12, background: isSel ? 'var(--c-blue-50)' : 'var(--c-white)' }}
                      >
                        <div>
                          <div className="u-display-flex u-justify-content-space-between u-align-items-center u-flex-wrap-wrap u-gap-0p4rem u-margin-bottom-0p35rem">
                            <button
                              type="button"
                              data-focus-key={`complaint-${c.id}`}
                              className="link-btn u-font-weight-700 u-font-size-0p95rem u-padding-0"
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
                          <div className="u-font-weight-600 u-font-size-0p94rem u-margin-bottom-0p25rem u-overflow-wrap-anywhere">
                            {c.subject_property_address || c.subject_person_name || '—'}
                          </div>
                          <div className="muted u-font-size-0p82rem u-display-flex u-flex-wrap-wrap u-gap-0p4rem">
                            <span>Received {formatDate(c.created_at)}</span>
                            {c.ordinance_section && <span>· {c.ordinance_section}</span>}
                          </div>
                        </div>
                        <div className="u-font-size-0p85rem u-padding-top-0p45rem u-border-top-1px-solid-slate-100 u-overflow-wrap-anywhere">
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
              <div className="u-border-1px-solid-gray-200 u-border-radius-8px u-padding-12px u-display-grid u-gap-8px">
                <div className="u-display-flex u-justify-content-space-between u-align-items-center">
                  <h2 ref={detailHeadingRef} tabIndex={-1} className="u-margin-0 u-font-size-1p1rem">{selected.complaint_number}</h2>
                  <button type="button" className="btn sm" onClick={() => { setSelected(null); onItemChange?.(''); }}>Close</button>
                </div>
                <div><ComplaintStatusBadge status={selected.status} /></div>
                <div><strong>Property:</strong> {selected.subject_property_address || '—'}</div>
                <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
                <div><strong>Conduct:</strong> {selected.conduct_description}</div>
                {selected.investigation_report && (
                  <div className="u-background-slate-50 u-padding-8px u-border-radius-6px">
                    <strong>Investigation Report:</strong> {selected.investigation_report}
                  </div>
                )}
                {selected.final_resolution && (
                  <div className="u-background-green-50 u-padding-8px u-border-radius-6px">
                    <strong>Final Resolution:</strong> {selected.final_resolution}
                  </div>
                )}
                {(selected.messages || []).length > 0 && (
                  <div>
                    <strong>Updates:</strong>
                    <div className="u-display-grid u-gap-6px u-margin-top-4px">
                      {selected.messages.map((m) => (
                        <div key={m.id} className="u-background-slate-50 u-padding-8px u-border-radius-6px u-font-size-13px">
                          <div className="u-display-flex u-justify-content-space-between u-margin-bottom-2px">
                            <strong>{m.sender_username || 'City Staff'}</strong>
                            <span className="muted u-font-size-11px">{formatDate(m.created_at)}</span>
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
                    <ul className="u-margin-4px-0-0 u-padding-left-18px">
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

