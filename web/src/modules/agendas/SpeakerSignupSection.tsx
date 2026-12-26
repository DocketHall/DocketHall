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
import { formatApiError, ApiError } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { validationError } from '../../core/http.js';
import { publicRequest } from '../../core/publicRequest.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { AgendaItem, Speaker } from './types.js';
import { receiptNote } from '../../core/receiptNote.js';

const STANCE_LABELS = {
  in_favor: 'In Favor',
  opposed: 'Opposed',
  neutral: 'Neutral / Info',
};

interface SpeakerSignupSectionProps {
  agendaId: number;
  items?: Pick<AgendaItem, 'id' | 'position' | 'title'>[];
  me?: UserPayload | null;
  /** False once the day of the meeting has passed. The list still shows who signed up. */
  open?: boolean;
}

export default function SpeakerSignupSection({ agendaId, items = [], me = null, open = true }: SpeakerSignupSectionProps) {
  const initialContact = loadKnownContact(me);
  const [speakers, setSpeakers] = useState<Speaker[]>([]);
  const [speakerName, setSpeakerName] = useState(initialContact.name);
  const [organization, setOrganization] = useState(initialContact.organization);
  const [email, setEmail] = useState(initialContact.email);
  const [phone, setPhone] = useState(initialContact.phone);
  const [itemId, setItemId] = useState('');
  const [stance, setStance] = useState('neutral');
  const [topicNote, setTopicNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState('');
  const [cancelToken, setCancelToken] = useState('');
  const [err, setErr] = useState<string | Error>('');
  const [loadErr, setLoadErr] = useState(false);

  const loadSpeakers = useCallback(async (fresh = false) => {
    if (!agendaId) return;
    try {
      const r = await publicRequest(`/api/agendas/public/${agendaId}/speakers`, fresh ? { cache: 'reload' } : {});
      if (!r.ok) throw new Error('Speaker list unavailable');
      const d = await r.json();
      setSpeakers(Array.isArray(d) ? d : []);
      setLoadErr(false);
    } catch {
      setLoadErr(true);
    }
  }, [agendaId]);

  useEffect(() => {
    loadSpeakers();
  }, [loadSpeakers]);

  // Who is signed in can be known only after the form is shown. What was typed stays.
  useEffect(() => {
    if (!me) return;
    const known = loadKnownContact(me);
    setSpeakerName((typed) => typed || known.name);
    setEmail((typed) => typed || known.email);
  }, [me]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (submitting || !speakerName.trim()) return;
    if (!email.trim() && !phone.trim()) {
      setMsg('');
      setErr(validationError([
        { loc: ['body', 'email'], msg: 'Give an email address or a phone number, so that the city can reach you.' },
        { loc: ['body', 'phone'], msg: '' },
      ]));
      return;
    }
    setSubmitting(true);
    setErr('');
    setMsg('');
    try {
      const r = await publicRequest(`/api/agendas/public/${agendaId}/speakers`, {
        method: 'POST',
        json: {
          agenda_item_id: itemId ? Number(itemId) : null,
          speaker_name: speakerName.trim(),
          organization: organization.trim(),
          email: email.trim(),
          phone: phone.trim(),
          stance,
          topic_note: topicNote.trim(),
        },
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new ApiError(formatApiError(d, 'Could not submit speaker sign-up'), r.status, d?.detail);
      saveKnownContact({ name: speakerName, email, phone, organization });
      setCancelToken(d.cancel_token || '');
      setMsg(`Signed up! You are #${d.queue_place} in the speaker queue. ${receiptNote(d.receipt_held_back, email)}`.trim());
      setTopicNote('');
      await loadSpeakers(true); // the browser may have kept the list from before the change
    } catch (ex) {
      // What a failed request or upload throws is an Error.
      setErr((ex as Error).message ? ex as Error : 'Sign-up failed');
    } finally {
      setSubmitting(false);
    }
  }

  async function cancelSignup() {
    setErr('');
    try {
      const r = await publicRequest(`/api/agendas/public/speaker-signups/cancel?token=${encodeURIComponent(cancelToken)}`, { method: 'POST' });
      if (!r.ok) throw new Error('Your sign-up could not be cancelled. Contact the clerk.');
      setCancelToken('');
      setMsg('Your sign-up is cancelled.');
      await loadSpeakers(true); // the browser may have kept the list from before the change
    } catch (ex) {
      setErr(ex as Error);
    }
  }

  return (
    <div className="divided">
      <h3 className="panel-title">Public Speaker Sign-Up ({speakers.length})</h3>
      {loadErr && (
        <p role="alert" className="text-error small-text flush-top gap-below-sm">
          The speaker list could not be loaded.{' '}
          <button type="button" className="btn sm" onClick={() => loadSpeakers()}>Try Again</button>
        </p>
      )}
      {speakers.length > 0 && (
        <div className="stack-sm gap-below">
          {speakers.map((s) => (
            <div
              key={s.id}
              style={{
                padding: '.4rem .6rem',
                borderRadius: '6px',
                border: '1px solid var(--cd-slate-200)',
                background: s.status === 'speaking' ? 'var(--cd-blue-50)' : 'var(--cd-white)',
                fontSize: '.84rem',
                display: 'flex',
                justifyContent: 'space-between',
                gap: '.5rem',
                flexWrap: 'wrap',
              }}
            >
              <span>
                <strong>{s.queue_place ? `#${s.queue_place} ` : ''}{s.speaker_name}</strong>
                {s.organization ? ` (${s.organization})` : ''}
                {s.item_title ? ` · ${s.item_title}` : ' · General Public Comment'}
              </span>
              <span>
                <span className="badge">{STANCE_LABELS[s.stance as keyof typeof STANCE_LABELS] /* any other stance finds no label */ || s.stance}</span>{' '}
                <StatusBadge status={s.status} />
              </span>
            </div>
          ))}
        </div>
      )}

      {!open && <p className="muted small-text">This meeting is over, so speaker sign-up is closed.</p>}
      {open && (
        <form className="form-stack" onSubmit={handleSubmit}>
          <div className="field-row">
            <Field label="Your Name" required>
              <input name="speaker_name" autoComplete="name" maxLength={140} value={speakerName} onChange={(e) => setSpeakerName(e.target.value)} />
            </Field>
            <Field label="Organization / Neighborhood (optional)">
              <input name="organization" autoComplete="organization" maxLength={160} value={organization} onChange={(e) => setOrganization(e.target.value)} />
            </Field>
          </div>
          <p className="field-hint">Give an email address or a phone number, or both, so that the city can reach you.</p>
          <div className="field-row">
            <Field label="Email">
              <input name="email" type="email" autoComplete="email" maxLength={200} value={email} onChange={(e) => setEmail(e.target.value)} />
            </Field>
            <Field label="Phone">
              <input name="phone" type="tel" autoComplete="tel" maxLength={60} value={phone} onChange={(e) => setPhone(e.target.value)} />
            </Field>
          </div>
          <div className="field-row">
            <Field label="Agenda item">
              <select name="agenda_item_id" value={itemId} onChange={(e) => setItemId(e.target.value)}>
                <option value="">General Public Comment</option>
                {items.map((it) => (
                  <option key={it.id} value={it.id}>{it.position}. {it.title}</option>
                ))}
              </select>
            </Field>
            <Field label="Your stance">
              <select name="stance" value={stance} onChange={(e) => setStance(e.target.value)}>
                <option value="neutral">Neutral / Informational</option>
                <option value="in_favor">In Favor</option>
                <option value="opposed">Opposed</option>
              </select>
            </Field>
          </div>
          <Field label="Topic / Comment summary (optional)">
            <input name="topic_note" maxLength={500} value={topicNote} onChange={(e) => setTopicNote(e.target.value)} />
          </Field>
          <p className="field-hint">
            Your name, agenda item and stance are shown on this page. Your organization is shown once you are called to speak.
            Only city staff see your email, phone and topic.
          </p>
          <FormError error={err} />
          {msg && <div role="status" className="text-success small-text">{msg}</div>}
          {cancelToken && (
            <div className="form-actions">
              <button type="button" className="btn sm" onClick={cancelSignup}>Cancel My Sign-Up</button>
            </div>
          )}
          <div className="form-actions">
            <BusyButton type="submit" className="btn primary" busy={submitting}>
              {submitting ? 'Submitting…' : 'Sign Up to Speak'}
            </BusyButton>
          </div>
        </form>
      )}
    </div>
  );
}
