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
import { safeHttpUrl } from '../core/safeUrl.js';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';

const EMPTY_REG = {
  participant_name: '',
  participant_age: '',
  guardian_name: '',
  contact_email: '',
  contact_phone: '',
  emergency_contact: '',
  notes: '',
};

export default function ProgramsPublicSection({ me = null, stripeEnabled = false }) {
  const initialContact = loadKnownContact(me);
  const [programs, setPrograms] = useState([]);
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

  const [lookupNum, setLookupNum] = useState('');
  const [lookupRes, setLookupRes] = useState(null);
  const [lookupErr, setLookupErr] = useState('');

  const loadPrograms = useCallback(async () => {
    try {
      const r = await fetch('/api/calendar/programs/public');
      if (r.ok) {
        const d = await r.json();
        setPrograms(Array.isArray(d) ? d : []);
      }
    } catch {
      // ignore public load errors
    }
  }, []);

  useEffect(() => {
    loadPrograms();
  }, [loadPrograms]);

  if (!programs.length && !lastReg) return null;

  async function submitRegistration(e) {
    e.preventDefault();
    if (!selectedProg) return;
    setSubmitting(true);
    setRegMsg(null);
    setLastReg(null);
    try {
      const r = await fetch(`/api/calendar/programs/${selectedProg.id}/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify(regForm),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || 'Registration failed');
      setLastReg(d);
      saveKnownContact({
        email: regForm.contact_email,
        phone: regForm.contact_phone,
      });
      setRegMsg({
        isError: false,
        text: `${d.registration_number}: ${d.participant_name} is ${d.status} for ${d.program_title}.`,
      });
      setSelectedProg(null);
      setRegForm({
        ...EMPTY_REG,
        contact_email: regForm.contact_email,
        contact_phone: regForm.contact_phone,
      });
      await loadPrograms();
    } catch (err) {
      setRegMsg({ isError: true, text: err.message || 'Registration failed' });
    } finally {
      setSubmitting(false);
    }
  }

  async function startPayment(reg) {
    setPaying(true);
    try {
      const r = await fetch('/api/payments/checkout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({
          item_type: 'program_registration',
          item_id: reg.id,
          reference_number: reg.registration_number || '',
        }),
      });
      const d = await r.json().catch(() => ({}));
      const safeUrl = safeHttpUrl(d?.checkout_url);
      if (!r.ok || !safeUrl) throw new Error(d.detail || 'Unable to start payment');
      window.location.href = safeUrl;
    } catch (err) {
      setRegMsg({ isError: true, text: err.message || 'Payment failed' });
      setPaying(false);
    }
  }

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <h2 style={{ marginTop: 0 }}>Parks &amp; Recreation Programs</h2>
      <p className="muted" style={{ marginTop: '-.25rem', fontSize: '.9rem' }}>
        Register online for classes, youth sports, camps, and community activities.
      </p>

      {regMsg && (
        <div
          role={regMsg.isError ? 'alert' : 'status'}
          style={{
            marginBottom: '.75rem',
            padding: '.65rem .85rem',
            borderRadius: '8px',
            border: `1px solid ${regMsg.isError ? '#dc2626' : '#16a34a'}`,
            background: regMsg.isError ? '#fef2f2' : '#f0fdf4',
            color: regMsg.isError ? '#991b1b' : '#166534',
            fontSize: '.9rem',
          }}
        >
          <div>{regMsg.text}</div>
          {!regMsg.isError && lastReg && stripeEnabled && lastReg.payment_status === 'unpaid' && lastReg.status === 'confirmed' && (
            <button
              type="button"
              className="btn sm primary"
              style={{ marginTop: '.5rem' }}
              disabled={paying}
              onClick={() => startPayment(lastReg)}
            >
              {paying ? 'Redirecting…' : `Pay Registration Fee (${lastReg.fee_amount})`}
            </button>
          )}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '.75rem' }}>
        {programs.map((p) => {
          const spotsText = p.capacity > 0
            ? (p.is_full ? 'Full (Waitlist open)' : `${p.spots_remaining} of ${p.capacity} spots left`)
            : 'Open enrollment';
          return (
            <div
              key={p.id}
              style={{
                border: '1px solid var(--border, #e2e8f0)',
                borderRadius: '8px',
                padding: '.8rem',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '.5rem',
              }}
            >
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '.4rem', alignItems: 'flex-start' }}>
                  <strong>{p.title}</strong>
                  <span className="badge">{p.category}</span>
                </div>
                <div className="muted" style={{ fontSize: '.82rem', marginTop: '.25rem' }}>
                  {p.start_date}{p.end_date ? ` – ${p.end_date}` : ''}
                  {p.schedule_summary ? ` · ${p.schedule_summary}` : ''}
                </div>
                {(p.location || p.age_group || p.instructor) && (
                  <div className="muted" style={{ fontSize: '.8rem', marginTop: '.2rem' }}>
                    {[p.age_group, p.location, p.instructor ? `Instructor: ${p.instructor}` : ''].filter(Boolean).join(' · ')}
                  </div>
                )}
                {p.description && <p style={{ fontSize: '.85rem', margin: '.4rem 0 0' }}>{p.description}</p>}
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '.4rem', borderTop: '1px solid #f1f5f9' }}>
                <div style={{ fontSize: '.82rem' }}>
                  <strong>{p.fee_amount}</strong> · <span className="muted">{spotsText}</span>
                </div>
                {p.status === 'open' ? (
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
                  </button>
                ) : (
                  <span className="badge draft">Closed</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {selectedProg && (
        <form
          onSubmit={submitRegistration}
          style={{
            marginTop: '1rem',
            padding: '.9rem',
            border: '1px solid #cbd5e1',
            borderRadius: '8px',
            background: '#f8fafc',
            display: 'grid',
            gap: '.6rem',
            maxWidth: 680,
          }}
        >
          <div className="between">
            <h3 id="prog-reg-form-heading" tabIndex={-1} style={{ margin: 0, fontSize: '1rem' }}>
              {selectedProg.is_full ? 'Join Waitlist' : 'Register'}: {selectedProg.title} ({selectedProg.fee_amount})
            </h3>
            <button type="button" className="btn sm" onClick={() => setSelectedProg(null)}>Cancel</button>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '.55rem' }}>
            <div>
              <label htmlFor="prog-part-name">Participant Name *</label>
              <input id="prog-part-name" autoComplete="name" required value={regForm.participant_name} onChange={(e) => setRegForm((f) => ({ ...f, participant_name: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="prog-part-age">Participant Age</label>
              <input id="prog-part-age" value={regForm.participant_age} onChange={(e) => setRegForm((f) => ({ ...f, participant_age: e.target.value }))} placeholder="Optional" />
            </div>
            <div>
              <label htmlFor="prog-guardian">Parent / Guardian (if youth)</label>
              <input id="prog-guardian" value={regForm.guardian_name} onChange={(e) => setRegForm((f) => ({ ...f, guardian_name: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="prog-email">Contact Email *</label>
              <input id="prog-email" type="email" autoComplete="email" required value={regForm.contact_email} onChange={(e) => setRegForm((f) => ({ ...f, contact_email: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="prog-phone">Contact Phone</label>
              <input id="prog-phone" type="tel" autoComplete="tel" value={regForm.contact_phone} onChange={(e) => setRegForm((f) => ({ ...f, contact_phone: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="prog-emerg">Emergency Contact</label>
              <input id="prog-emerg" value={regForm.emergency_contact} onChange={(e) => setRegForm((f) => ({ ...f, emergency_contact: e.target.value }))} placeholder="Name & phone" />
            </div>
          </div>
          <div>
            <label htmlFor="prog-notes">Notes / Allergies</label>
            <textarea id="prog-notes" rows={2} value={regForm.notes} onChange={(e) => setRegForm((f) => ({ ...f, notes: e.target.value }))} />
          </div>
          <div>
            <button type="submit" className="btn sm primary" disabled={submitting}>
              {submitting ? 'Submitting…' : (selectedProg.is_full ? 'Submit Waitlist Request' : 'Complete Registration')}
            </button>
          </div>
        </form>
      )}

      <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid #e2e8f0', maxWidth: 680 }}>
        <strong style={{ fontSize: '.92rem', display: 'block', marginBottom: '.4rem' }}>Check Program Registration Status</strong>
        <form
          className="row"
          style={{ gap: '.5rem' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setLookupErr('');
            setLookupRes(null);
            try {
              const r = await fetch(`/api/calendar/programs/registrations/public-lookup?registration_number=${encodeURIComponent(lookupNum.trim())}`);
              const d = await r.json().catch(() => ({}));
              if (!r.ok) throw new Error(d.detail || 'Registration not found');
              setLookupRes(d);
            } catch (ex) {
              setLookupErr(ex.message || 'Not found');
            }
          }}
        >
          <input
            aria-label="Registration number"
            placeholder="Enter Registration # (e.g. REG-2026-0001)"
            value={lookupNum}
            onChange={(e) => setLookupNum(e.target.value)}
            style={{ flex: 1 }}
          />
          <button type="submit" className="btn sm">Check Status</button>
        </form>
        {lookupErr && <div className="error-msg" role="alert" style={{ marginTop: '.4rem' }}>{lookupErr}</div>}
        {lookupRes && (
          <div role="status" aria-live="polite" style={{ marginTop: '.5rem', padding: '.6rem', border: '1px solid #cbd5e1', borderRadius: 6, background: '#f8fafc', fontSize: '.88rem' }}>
            <strong>{lookupRes.registration_number}</strong> — {lookupRes.participant_name} in {lookupRes.program_title}{' '}
            <span className="badge draft">{lookupRes.status}</span>{' '}
            <span className="badge">{lookupRes.payment_status} ({lookupRes.fee_amount || '$0'})</span>
          </div>
        )}
      </div>
    </div>
  );
}
