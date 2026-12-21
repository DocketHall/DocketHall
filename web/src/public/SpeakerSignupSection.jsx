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
import { formatApiError } from '../core/api.js';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';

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
      const r = await fetch(`/api/agendas/public/${agendaId}/speakers`);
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
    setSubmitting(true);
    setErr('');
    setMsg('');
    try {
      const r = await fetch(`/api/agendas/public/${agendaId}/speakers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({
          agenda_item_id: itemId ? Number(itemId) : null,
          speaker_name: speakerName.trim(),
          organization: organization.trim(),
          email: email.trim(),
          stance,
          topic_note: topicNote.trim(),
        }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(d, 'Could not submit speaker sign-up'));
      saveKnownContact({ name: speakerName, email, organization });
      setMsg(`Signed up! You are #${d.queue_order} in the speaker queue.`);
      setTopicNote('');
      await loadSpeakers();
    } catch (ex) {
      setErr(ex.message || 'Sign-up failed');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid #e2e8f0' }}>
      <h4 style={{ margin: '0 0 .5rem' }}>Public Speaker Sign-Up ({speakers.length})</h4>
      {loadErr && (
        <p role="alert" style={{ color: '#b91c1c', fontSize: '.85rem', margin: '0 0 .5rem' }}>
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
                border: '1px solid #e2e8f0',
                background: s.status === 'speaking' ? '#eff6ff' : '#fff',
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
                <span className={`badge ${s.status === 'speaking' ? 'active' : 'draft'}`}>{s.status}</span>
              </span>
            </div>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '.5rem' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.5rem' }}>
          <input
            className="input"
            required
            autoComplete="name"
            aria-label="Speaker name"
            aria-invalid={Boolean(err)}
            aria-describedby={err ? 'speaker-signup-err' : undefined}
            placeholder="Your Name *"
            value={speakerName}
            onChange={(e) => setSpeakerName(e.target.value)}
          />
          <input
            className="input"
            autoComplete="organization"
            aria-label="Organization or neighborhood (optional)"
            placeholder="Organization / Neighborhood (optional)"
            value={organization}
            onChange={(e) => setOrganization(e.target.value)}
          />
          <input
            className="input"
            type="email"
            autoComplete="email"
            aria-label="Speaker email (optional)"
            aria-invalid={Boolean(err)}
            aria-describedby={err ? 'speaker-signup-err' : undefined}
            placeholder="Email (optional)"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.5rem' }}>
          <select className="input" value={itemId} onChange={(e) => setItemId(e.target.value)} aria-label="Speaker agenda item">
            <option value="">General Public Comment</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>{it.position}. {it.title}</option>
            ))}
          </select>
          <select className="input" value={stance} onChange={(e) => setStance(e.target.value)} aria-label="Speaker stance">
            <option value="neutral">Neutral / Informational</option>
            <option value="in_favor">In Favor</option>
            <option value="opposed">Opposed</option>
          </select>
          <input
            className="input"
            aria-label="Topic or comment summary (optional)"
            placeholder="Topic / Comment summary (optional)"
            value={topicNote}
            onChange={(e) => setTopicNote(e.target.value)}
          />
        </div>
        {err && <div id="speaker-signup-err" role="alert" style={{ color: '#b91c1c', fontSize: '.85rem' }}>{err}</div>}
        {msg && <div role="status" style={{ color: '#15803d', fontSize: '.85rem' }}>{msg}</div>}
        <div>
          <button type="submit" className="btn sm primary" disabled={submitting || !speakerName.trim()}>
            {submitting ? 'Submitting…' : 'Sign Up to Speak'}
          </button>
        </div>
      </form>
    </div>
  );
}
