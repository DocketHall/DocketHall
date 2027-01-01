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

import React, { useRef, useState } from 'react';
import { useAppForm } from '../../core/form.js';
import { listOf, refresh, useLoaded } from '../../core/loaded.js';
import { publicFetch } from '../../core/publicFetch.js';
import LoadError from '../../core/LoadError.jsx';
import Tag from '../../core/Tag.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../core/contactPrefill.js';
import type { UserPayload } from '../../core/types.js';
import type { AgendaItem } from './types.js';
import SentConfirmation from '../../core/SentConfirmation.jsx';
import { receiptNote } from '../../core/receiptNote.js';
import { inWords } from '../../core/words.js';
import WordOptions from '../../core/WordOptions.jsx';
import ContactHint from '../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import type { PublicSpeakerOut } from '../../core/apiTypes/index.js';

interface SpeakerSignupSectionProps {
  agendaId: number;
  items?: Pick<AgendaItem, 'id' | 'position' | 'title'>[];
  me?: UserPayload | null;
  /** False once the day of the meeting has passed. The list still shows who signed up. */
  open?: boolean;
}

export default function SpeakerSignupSection({ agendaId, items = [], me = null, open = true }: SpeakerSignupSectionProps) {
  // Whoever has signed up keeps everything but the topic for the next item.
  const [blank, setBlank] = useState(() => {
    const { name, organization, email, phone } = loadKnownContact(me);
    return { speaker_name: name, organization, email, phone, agenda_item_id: '', stance: 'neutral', topic_note: '' };
  });
  /** What was just done here, and what else to say about it. */
  const [done, setDone] = useState<{ heading: string; note: string } | null>(null);
  const [cancelToken, setCancelToken] = useState('');

  // After a change the browser may still have the list from before it.
  const changed = useRef(false);
  const list = useLoaded<PublicSpeakerOut[]>('one', `/api/agendas/public/${agendaId}/speakers`, (at) => publicFetch(at, changed.current ? { cache: 'reload' } : {}));
  const speakers = listOf(list.data);
  const showChange = () => {
    changed.current = true;
    return refresh('/api/agendas');
  };

  const form = useAppForm({
    values: blank,
    blankAfter: true,
    send: ({ speaker_name, organization, email, phone, agenda_item_id, stance, topic_note }) => {
      setDone(null);
      return publicFetch<PublicSpeakerOut>(`/api/agendas/public/${agendaId}/speakers`, {
        body: {
          agenda_item_id: agenda_item_id ? Number(agenda_item_id) : null,
          speaker_name: speaker_name.trim(),
          organization: organization.trim(),
          email: email.trim(),
          phone: phone.trim(),
          stance,
          topic_note: topic_note.trim(),
        },
        fallback: 'Could not submit speaker sign-up',
      });
    },
    done: (signed, values) => {
      const { speaker_name, organization, email, phone } = values;
      saveKnownContact({ name: speaker_name, email, phone, organization });
      setBlank({ ...values, topic_note: '' });
      setCancelToken(signed.cancel_token || '');
      setDone({ heading: `Signed up! You are #${signed.queue_place} in the speaker queue.`, note: receiptNote(signed.receipt_held_back, email) });
      return showChange();
    },
  });
  useLateContact(me, ({ name, organization, email, phone }) => form.prefill({ speaker_name: name, organization, email, phone }));

  async function cancelSignup() {
    form.setError(null);
    try {
      await publicFetch(`/api/agendas/public/speaker-signups/cancel?token=${encodeURIComponent(cancelToken)}`, {
        method: 'POST', fallback: 'Your sign-up could not be cancelled. Contact the clerk.',
      });
      setCancelToken('');
      setDone({ heading: 'Your sign-up is cancelled.', note: '' });
      await showChange();
    } catch (ex) {
      form.setError(ex);
    }
  }

  return (
    <div className="divided">
      <h3 className="panel-title">Public Speaker Sign-Up ({speakers.length})</h3>
      {list.error && (
        <LoadError what="The speaker list" onRetry={list.reload} />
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
                <Tag>{inWords('speaker_stance', s.stance)}</Tag>{' '}
                <StatusBadge kind="speaker_status" status={s.status} />
              </span>
            </div>
          ))}
        </div>
      )}

      {!open && <p className="muted small-text">This meeting is over, so speaker sign-up is closed.</p>}
      {open && (
        <Form of={form} className="form-stack">
          <div className="field-row">
            <Field label="Your Name" required>
              <input autoComplete="name" maxLength={140} {...form.register('speaker_name')} />
            </Field>
            <Field label="Organization / Neighborhood (optional)">
              <input autoComplete="organization" maxLength={160} {...form.register('organization')} />
            </Field>
          </div>
          <ContactHint />
          <div className="field-row">
            <Field label="Email">
              <input type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('email')} />
            </Field>
            <Field label="Phone">
              <input type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('phone')} />
            </Field>
          </div>
          <div className="field-row">
            <Field label="Agenda item">
              <select {...form.register('agenda_item_id')}>
                <option value="">General Public Comment</option>
                {items.map((it) => (
                  <option key={it.id} value={it.id}>{it.position}. {it.title}</option>
                ))}
              </select>
            </Field>
            <Field label="Your stance">
              <select {...form.register('stance')}>
                <WordOptions kind="speaker_stance" />
              </select>
            </Field>
          </div>
          <Field label="Topic / Comment summary (optional)">
            <input maxLength={500} {...form.register('topic_note')} />
          </Field>
          <p className="field-hint">
            Your name, agenda item and stance are shown on this page. Your organization is shown once you are called to speak.
            Only city staff see your email, phone and topic.
          </p>
          {done && (
            <SentConfirmation key={done.heading} heading={done.heading}>
              {done.note && <p>{done.note}</p>}
              {cancelToken && <button type="button" className="btn sm" onClick={cancelSignup}>Cancel My Sign-Up</button>}
            </SentConfirmation>
          )}
          <div className="form-actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Submitting…' : 'Sign Up to Speak'}
            </BusyButton>
          </div>
        </Form>
      )}
    </div>
  );
}
