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
import FormError from '../../core/FormError.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { publicRequest } from '../../core/publicRequest.js';

const STANCE_LABELS = {
  in_favor: 'In Favor',
  opposed: 'Opposed',
  neutral: 'Neutral / Info',
};

export default function SpeakerSignupSection({ agendaId, items = [] }) {
  const initialContact = loadKnownContact();
  const [speakers, setSpeakers] = useState([]);
  const [speakerName, setSpeakerName] = useState(initialContact.name);
  const [organization, setOrganization] = useState(initialContact.organization);
  const [email, setEmail] = useState(initialContact.email);
  const [itemId, setItemId] = useState('');
  const [stance, setStance] = useState('neutral');
  const [topicNote, setTopicNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [loadErr, setLoadErr] = useState(false);

  const loadSpeakers = useCallback(async () => {
    if (!agendaId) return;
    try {
      const r = await publicRequest(`/api/agendas/public/${agendaId}/speakers`);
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

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting || !speakerName.trim()) return;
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
          stance,
          topic_note: topicNote.trim(),
        },
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new ApiError(formatApiError(d, 'Could not submit speaker sign-up'), r.status, d?.detail);
      saveKnownContact({ name: speakerName, email, organization });
      setMsg(`Signed up! You are #${d.queue_order} in the speaker queue.`);
      setTopicNote('');
      await loadSpeakers();
    } catch (ex) {
      setErr(ex.message ? ex : 'Sign-up failed');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid var(--cd-slate-200)' }}>
      <h3 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Public Speaker Sign-Up ({speakers.length})</h3>
      {loadErr && (
        <p role="alert" style={{ color: 'var(--cd-red-700)', fontSize: '.85rem', margin: '0 0 .5rem' }}>
          The speaker list could not be loaded.{' '}
          <button type="button" className="btn sm" onClick={loadSpeakers}>Try Again</button>
        </p>
      )}
      {speakers.length > 0 && (
        <div style={{ display: 'grid', gap: '.35rem', marginBottom: '.75rem' }}>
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
                <strong>#{s.queue_order} {s.speaker_name}</strong>
                {s.organization ? ` (${s.organization})` : ''}
                {s.item_title ? ` · ${s.item_title}` : ' · General Public Comment'}
              </span>
              <span>
                <span className="badge">{STANCE_LABELS[s.stance] || s.stance}</span>{' '}
                <StatusBadge status={s.status} />
              </span>
            </div>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '.5rem' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.5rem', alignItems: 'end' }}>
          <label>
            <span>Your Name *</span>
            <input
              className="input"
              name="speaker_name"
              required
              autoComplete="name"
              value={speakerName}
              onChange={(e) => setSpeakerName(e.target.value)}
            />
          </label>
          <label>
            <span>Organization / Neighborhood (optional)</span>
            <input
              className="input"
              name="organization"
              autoComplete="organization"
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
            />
          </label>
          <label>
            <span>Email (optional)</span>
            <input
              className="input"
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.5rem', alignItems: 'end' }}>
          <label>
            <span>Agenda item</span>
            <select className="input" name="agenda_item_id" value={itemId} onChange={(e) => setItemId(e.target.value)}>
              <option value="">General Public Comment</option>
              {items.map((it) => (
                <option key={it.id} value={it.id}>{it.position}. {it.title}</option>
              ))}
            </select>
          </label>
          <label>
            <span>Your stance</span>
            <select className="input" name="stance" value={stance} onChange={(e) => setStance(e.target.value)}>
              <option value="neutral">Neutral / Informational</option>
              <option value="in_favor">In Favor</option>
              <option value="opposed">Opposed</option>
            </select>
          </label>
          <label>
            <span>Topic / Comment summary (optional)</span>
            <input
              className="input"
              name="topic_note"
              value={topicNote}
              onChange={(e) => setTopicNote(e.target.value)}
            />
          </label>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: '.82rem' }}>
          Your name, agenda item and stance are shown on this page. Your organization is shown once you are called to speak.
          Only city staff see your email and topic.
        </p>
        <FormError error={err} />
        {msg && <div role="status" style={{ color: 'var(--cd-green-700)', fontSize: '.85rem' }}>{msg}</div>}
        <div>
          <BusyButton type="submit" className="btn sm primary" busy={submitting}>
            {submitting ? 'Submitting…' : 'Sign Up to Speak'}
          </BusyButton>
        </div>
      </form>
    </div>
  );
}
