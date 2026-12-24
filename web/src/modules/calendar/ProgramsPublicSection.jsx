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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { formatDateOnly, formatDate } from '../../core/api.js';
import StatusBadge from '../../core/StatusBadge.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { hasPayableFee } from '../../core/money.js';
import { publicJson, startCheckout } from '../../public/publicJson.js';
import { replaceUrl } from '../../core/router.js';

const EMPTY_REG = {
  participant_name: '',
  participant_age: '',
  guardian_name: '',
  contact_email: '',
  contact_phone: '',
  emergency_contact: '',
  notes: '',
};

// What a registrant must do before a held spot is released.
function holdText(reg) {
  if (reg?.status === 'waitlisted' && reg.confirmation_emailed) return 'Open the link we emailed you within 1 day to keep your turn.';
  if (!reg?.hold_expires_at) return '';
  const until = formatDate(reg.hold_expires_at);
  if (hasPayableFee(reg.fee_amount) && reg.confirmation_emailed) {
    return `Your spot is held until ${until}. Open the link we emailed you to get more time to pay, or pay the fee now.`;
  }
  if (hasPayableFee(reg.fee_amount)) return `Your spot is held until ${until}. Pay the fee online or at City Hall to keep it.`;
  if (reg.confirmation_emailed) return `Your spot is held until ${until}. Open the link we emailed you to confirm it.`;
  return `Your spot is held until ${until}. Confirm it from the link in your email, or contact the city.`;
}

// What the emailed link did.
function confirmedText(d) {
  if (d.status === 'waitlisted') return `${d.registration_number}: your turn on the waitlist for ${d.program_title} is confirmed. We will email you when a spot opens.`;
  if (d.hold_expires_at) return `${d.registration_number}: your spot in ${d.program_title} is held until ${formatDate(d.hold_expires_at)}. Pay the fee online or at City Hall to keep it.`;
  return `${d.registration_number}: your spot in ${d.program_title} is confirmed.`;
}

function pendingConfirmation() {
  const params = new URLSearchParams(window.location.search);
  const token = params.get('confirm_registration') || '';
  const programId = Number(params.get('program'));
  return token && Number.isInteger(programId) && programId > 0 ? { token, programId } : null;
}

/** With a programId, the page of that one program: its form is open and no others are listed. */
export default function ProgramsPublicSection({ me = null, stripeEnabled = false, programId = null }) {
  const single = programId !== null;
  const initialContact = loadKnownContact(me);
  const [programs, setPrograms] = useState([]);
  const [loadError, setLoadError] = useState('');
  const [selectedProg, setSelectedProg] = useState(null);
  const [regForm, setRegForm] = useState({
    ...EMPTY_REG,
    contact_email: initialContact.email,
    contact_phone: initialContact.phone,
  });
  useEffect(() => {
    if (me?.email) {
      setRegForm((f) => (f.contact_email ? f : { ...f, contact_email: me.email.trim() }));
    }
  }, [me?.email]);
  const [submitting, setSubmitting] = useState(false);
  const [regMsg, setRegMsg] = useState(null);
  const [lastReg, setLastReg] = useState(null);
  const [paying, setPaying] = useState(false);

  const [toConfirm, setToConfirm] = useState(pendingConfirmation);
  const [confirming, setConfirming] = useState(false);
  // The confirm button goes away once it works, so the result takes focus.
  const msgRef = useRef(null);
  useEffect(() => { if (regMsg?.takeFocus) msgRef.current?.focus(); }, [regMsg]);

  const [lookupNum, setLookupNum] = useState('');
  const [lookupRes, setLookupRes] = useState(null);
  const [lookupErr, setLookupErr] = useState('');
  const [lookupBusy, setLookupBusy] = useState(false);

  const loadPrograms = useCallback(async () => {
    try {
      const d = await publicJson('/api/calendar/programs/public');
      setPrograms(Array.isArray(d) ? d : []);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message);
    }
  }, []);

  useEffect(() => {
    loadPrograms();
  }, [loadPrograms]);

  const openedRef = useRef(false);
  useEffect(() => {
    if (!single || openedRef.current || !programs.length) return;
    openedRef.current = true;
    const only = programs.find((p) => p.id === programId);
    if (only?.status === 'open') setSelectedProg(only);
  }, [single, programId, programs]);

  const shown = single ? programs.filter((p) => p.id === programId) : programs;

  if (!single && !programs.length && !lastReg && !loadError && !toConfirm && !regMsg) return null;

  async function confirmSpot() {
    setConfirming(true);
    try {
      const d = await publicJson(`/api/calendar/programs/${toConfirm.programId}/register`, {
        method: 'POST',
        body: JSON.stringify({ confirm_token: toConfirm.token }),
      }, 'Your spot could not be confirmed');
      setRegMsg({ isError: false, text: confirmedText(d), takeFocus: true });
      setLookupNum(d.registration_number);
      setToConfirm(null);
      const rest = new URLSearchParams(window.location.search);
      rest.delete('confirm_registration');
      rest.delete('program');
      const qs = rest.toString();
      replaceUrl(`${window.location.pathname}${qs ? `?${qs}` : ''}${window.location.hash}`, window.history.state);
    } catch (err) {
      setRegMsg({ isError: true, text: err.message || 'Your spot could not be confirmed' });
    } finally {
      setConfirming(false);
    }
  }

  async function submitRegistration(e) {
    e.preventDefault();
    if (!selectedProg || submitting) return;
    setSubmitting(true);
    setRegMsg(null);
    setLastReg(null);
    try {
      const d = await publicJson(`/api/calendar/programs/${selectedProg.id}/register`, {
        method: 'POST',
        body: JSON.stringify(regForm),
      }, 'Registration failed');
      setLastReg(d);
      setLookupNum(d.registration_number || '');
      saveKnownContact({
        email: regForm.contact_email,
        phone: regForm.contact_phone,
      });
      setRegMsg({
        isError: false,
        text: d.hold_expires_at
          ? `${d.registration_number}: ${d.participant_name} is registered for ${d.program_title}. ${holdText(d)}`
          : `${d.registration_number}: ${d.participant_name} is ${d.status} for ${d.program_title}. ${holdText(d)}`.trim(),
      });
      setSelectedProg(null);
      setRegForm({
        ...EMPTY_REG,
        contact_email: regForm.contact_email,
        contact_phone: regForm.contact_phone,
      });
      await loadPrograms();
    } catch (err) {
      setRegMsg({ isError: true, text: err.message || 'Registration failed', field: true, error: err });
    } finally {
      setSubmitting(false);
    }
  }

  async function startPayment(reg) {
    setPaying(true);
    try {
      await startCheckout('program_registration', reg.id, reg.registration_number);
    } catch (err) {
      setRegMsg({ isError: true, text: err.message || 'Payment failed' });
      setPaying(false);
    }
  }

  const canPay = (reg) => stripeEnabled && reg?.id && reg.status === 'confirmed' && reg.payment_status === 'unpaid' && hasPayableFee(reg.fee_amount);

  return (
    <div className="card u-mt-100">
      <h2 className="u-mt-0">{single ? 'Registration' : <>Parks &amp; Recreation Programs</>}</h2>
      {!single && (
        <p className="muted u-mt-np25rem u-fs-90">
          Register online for classes, youth sports, camps, and community activities.
        </p>
      )}

      {toConfirm && (
        <div className="u-mb-75">
          <p className="u-m-0-0-p4rem">Confirm your program registration to keep your spot.</p>
          <BusyButton className="btn primary" busy={confirming} onClick={confirmSpot}>
            {confirming ? 'Confirming…' : 'Confirm My Spot'}
          </BusyButton>
        </div>
      )}

      {regMsg && !regMsg.field && (
        <div
          ref={msgRef}
          tabIndex={-1}
          role={regMsg.isError ? 'alert' : 'status'}
          style={{
            marginBottom: '.75rem',
            padding: '.65rem .85rem',
            borderRadius: '8px',
            border: `1px solid ${regMsg.isError ? 'var(--cd-red-600)' : 'var(--cd-green-600)'}`,
            background: regMsg.isError ? 'var(--cd-red-50)' : 'var(--cd-green-50)',
            color: regMsg.isError ? 'var(--cd-red-800)' : 'var(--cd-green-800)',
            fontSize: '.9rem',
          }}
        >
          <div>{regMsg.text}</div>
          {!regMsg.isError && canPay(lastReg) && (
            <button
              type="button"
              className="btn sm primary u-mt-50"
              aria-disabled={paying || undefined}
              onClick={() => { if (!paying) startPayment(lastReg); }}
            >
              {paying ? 'Redirecting…' : `Pay Registration Fee (${lastReg.fee_amount})`}
            </button>
          )}
        </div>
      )}

      {loadError && (
        <div role="alert" className="error-msg">
          Programs could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadPrograms}>Try Again</button>
        </div>
      )}

      <div className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-260px-1fr u-gap-75">
        {shown.map((p) => {
          const spotsText = p.capacity > 0
            ? (p.is_full ? 'Full (Waitlist open)' : `${p.spots_remaining} of ${p.capacity} spots left`)
            : 'Open enrollment';
          return (
            <div
              key={p.id}
              className="u-border-1px-solid-slate-200 u-radius-8px u-p-80 u-display-flex u-dir-column u-justify-space-between u-gap-50"
            >
              <div>
                <div className="u-display-flex u-justify-space-between u-gap-40 u-items-flex-start">
                  <strong>{single ? 'Details' : p.title}</strong>
                  <span className="badge">{p.category}</span>
                </div>
                <div className="muted u-fs-82 u-mt-25">
                  {formatDateOnly(p.start_date)}{p.end_date ? ` – ${formatDateOnly(p.end_date)}` : ''}
                  {p.schedule_summary ? ` · ${p.schedule_summary}` : ''}
                </div>
                {(p.location || p.age_group || p.instructor) && (
                  <div className="muted u-fs-80 u-mt-20">
                    {[p.age_group, p.location, p.instructor ? `Instructor: ${p.instructor}` : ''].filter(Boolean).join(' · ')}
                  </div>
                )}
                {!single && p.description && <p className="u-fs-85 u-m-p4rem-0-0">{p.description}</p>}
              </div>
              <div className="u-display-flex u-justify-space-between u-items-center u-pt-40 u-border-top-1px-solid-slate-100">
                <div className="u-fs-82">
                  <strong>{p.fee_amount}</strong> · <span className="muted">{spotsText}</span>
                </div>
                {p.status === 'open' ? (!(single && selectedProg) && (
                  <button
                    type="button"
                    className="btn sm primary"
                    onClick={() => {
                      setSelectedProg(p);
                      setRegMsg(null);
                      requestAnimationFrame(() => document.getElementById('prog-reg-form-heading')?.focus?.());
                    }}
                  >
                    {p.is_full ? 'Join Waitlist' : 'Register'}
                    {' '}<span className="sr-only">for {p.title}</span>
                  </button>
                )) : (
                  <span className="badge neutral">Closed</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {selectedProg && (
        <form
          onSubmit={submitRegistration}
          className="u-mt-100 u-p-90 u-border-1px-solid-slate-300 u-radius-8px u-bg-slate-50 u-display-grid u-gap-60 u-maxw-680px"
        >
          <div className="between">
            <h3 id="prog-reg-form-heading" tabIndex={-1} className="u-m-0 u-fs-100">
              {selectedProg.is_full ? 'Join Waitlist' : 'Register'}: {selectedProg.title} ({selectedProg.fee_amount})
            </h3>
            {!single && <button type="button" className="btn sm" onClick={() => setSelectedProg(null)}>Cancel</button>}
          </div>
          <div className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-200px-1fr u-gap-55">
            <div>
              <label htmlFor="prog-part-name">Participant Name *</label>
              <input id="prog-part-name" autoComplete="name" required value={regForm.participant_name} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, participant_name: value })); }} />
            </div>
            <div>
              <label htmlFor="prog-part-age">Participant Age</label>
              <input id="prog-part-age" value={regForm.participant_age} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, participant_age: value })); }} placeholder="Optional" />
            </div>
            <div>
              <label htmlFor="prog-guardian">Parent / Guardian (if youth)</label>
              <input id="prog-guardian" value={regForm.guardian_name} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, guardian_name: value })); }} />
            </div>
            <div>
              <label htmlFor="prog-email">Contact Email *</label>
              <input id="prog-email" type="email" autoComplete="email" required value={regForm.contact_email} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, contact_email: value })); }} />
            </div>
            <div>
              <label htmlFor="prog-phone">Contact Phone</label>
              <input id="prog-phone" type="tel" autoComplete="tel" value={regForm.contact_phone} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, contact_phone: value })); }} />
            </div>
            <div>
              <label htmlFor="prog-emerg">Emergency Contact</label>
              <input id="prog-emerg" value={regForm.emergency_contact} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, emergency_contact: value })); }} placeholder="Name & phone" />
            </div>
          </div>
          <div>
            <label htmlFor="prog-notes">Notes / Allergies</label>
            <textarea id="prog-notes" rows={2} value={regForm.notes} onChange={(e) => { const { value } = e.target; setRegForm((f) => ({ ...f, notes: value })); }} />
          </div>
          <FormError
            error={regMsg?.field ? (regMsg.error || regMsg.text) : null}
            fields={{ participant_name: 'prog-part-name', contact_email: 'prog-email', contact_phone: 'prog-phone' }}
          />
          <div>
            <BusyButton type="submit" className="btn sm primary" busy={submitting}>
              {submitting ? 'Submitting…' : (selectedProg.is_full ? 'Submit Waitlist Request' : 'Complete Registration')}
            </BusyButton>
          </div>
        </form>
      )}

      <div className="u-mt-100 u-pt-85 u-border-top-1px-solid-slate-200 u-maxw-680px">
        <h3 className="u-fs-92 u-m-0-0-p4rem">Check Program Registration Status</h3>
        <form
          className="row u-gap-50"
          onSubmit={async (e) => {
            e.preventDefault();
            setLookupErr('');
            setLookupRes(null);
            setLookupBusy(true);
            try {
              setLookupRes(await publicJson(
                `/api/calendar/programs/registrations/public-lookup?registration_number=${encodeURIComponent(lookupNum.trim())}`,
                {},
                'Registration not found',
              ));
            } catch (ex) {
              setLookupErr(ex.message);
            } finally {
              setLookupBusy(false);
            }
          }}
        >
          <label className="labelled-field">
            <span>Registration number (required)</span>
            <input
              aria-label="Registration number (required)"
              required
              placeholder="Registration # (required), e.g. REG-2026-0001"
              value={lookupNum}
              onChange={(e) => setLookupNum(e.target.value)}
            />
          </label>
          <BusyButton type="submit" className="btn sm" busy={lookupBusy}>{lookupBusy ? 'Checking…' : 'Check Status'}</BusyButton>
        </form>
        {lookupErr && <div className="error-msg u-mt-40" role="alert">{lookupErr}</div>}
        {lookupRes && (
          <div role="status" aria-live="polite" className="u-mt-50 u-p-60 u-border-1px-solid-slate-300 u-radius-6px u-bg-slate-50 u-fs-88">
            <strong>{lookupRes.registration_number}</strong> — {lookupRes.program_title}{' '}
            <StatusBadge status={lookupRes.status} />{' '}
            <span className="badge">{lookupRes.payment_status} ({lookupRes.fee_amount || '$0'})</span>
            {lookupRes.hold_expires_at && <div className="u-mt-35">{holdText(lookupRes)}</div>}
            {canPay(lookupRes) && (
              <div className="u-mt-50">
                <button type="button" className="btn sm primary" aria-disabled={paying || undefined} onClick={() => { if (!paying) startPayment(lookupRes); }}>
                  {paying ? 'Redirecting…' : `Pay Registration Fee Online (${lookupRes.fee_amount})`}
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
