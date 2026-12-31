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

import React, { useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useWatch } from 'react-hook-form';
import { useAppForm } from '../../../core/form.js';
import { useOpenRow } from '../rowForm.js';
import FormError from '../../../core/FormError.jsx';
import LiveStatus from '../../../core/LiveStatus.jsx';
import Tag from '../../../core/Tag.jsx';
import { api, formatDate, todayIso } from '../../../core/api.js';
import { listOf, type Loaded } from '../../../core/loaded.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { openInstead } from '../../../core/useEditAddress.js';
import { AudiencePicker } from './AudiencePicker.jsx';
import { DigestEditor } from './DigestEditor.jsx';
import { someoneIn, toggleIn } from './types.js';
import type { AudienceData, DigestIssue } from './types.js';
import type { DigestIssueOut, DigestListOut } from '../../../core/apiTypes/index.js';

export function DigestsTab({ audiences, list, showToast }: {
  audiences: AudienceData;
  list: Loaded<DigestListOut>;
  showToast: ShowToast;
}) {
  const digests = listOf(list.data?.digests);
  const { row: editing, open: startEdit, close } = useOpenRow<DigestIssue>('digest', digests.filter((d) => d.status !== 'sent'));
  const [digestMsg, setDigestMsg] = useState('');
  const say = (message: string) => {
    setDigestMsg(message);
    if (message) showToast(message, 'ok');
  };

  /** Its form is in its row of the list, so the row has to be there at once. */
  async function showSaved(saved: DigestIssueOut) {
    startEdit(saved);
    if (list.data) list.change((now) => ({ ...now, digests: now.digests.some((d) => d.id === saved.id) ? now.digests.map((d) => (d.id === saved.id ? saved : d)) : [saved, ...now.digests] }));
    else await list.reload();
  }

  const [blank, setBlank] = useState(() => {
    const today = todayIso();
    return { audiences: [] as string[], window_start: today, window_end: today, subject: '', subtitle: '', note: '' };
  });
  const form = useAppForm({
    values: blank,
    blankAfter: true,
    send: ({ audiences: chosen, ...values }) => {
      setDigestMsg('');
      return api<DigestIssueOut>('/api/communications/newsletters/digests/build', {
        method: 'POST',
        body: JSON.stringify({
          ...values, topic: someoneIn(chosen).join(','), subject: values.subject.trim(), subtitle: values.subtitle.trim(), note: values.note.trim(),
        }),
      });
    },
    done: async (created, { audiences: chosen, window_start, window_end }) => {
      setBlank((now) => ({ ...now, audiences: chosen, window_start, window_end }));
      await showSaved(created);
      say(`Created digest draft "${created.subject}".`);
    },
  });
  const selected = useWatch({ control: form.control, name: 'audiences' });

  return (
    <div className="card list-grid">
      <div>
        <h2 className="flush">Weekly Digest Builder &amp; Archive</h2>
        <p className="muted subtitle">
          Compose branded HTML newsletters with Announcements, Events, Meetings, and Notes, send a test preview to yourself, and publish to the public archive.
        </p>
      </div>
      <FormError error={list.failure} />
      <LiveStatus className="ok-msg">{digestMsg}</LiveStatus>

      <Form of={form} className="surface box-pad list-grid">
        <strong className="flush">Create New Digest Draft</strong>
        <AudiencePicker audiences={audiences} selected={selected} onToggle={(id) => form.set('audiences', toggleIn(selected, id))} />
        <div className="row">
          <Field label="Start Date" required>
            <input type="date" {...form.register('window_start')} />
          </Field>
          <Field label="End Date" required>
            <input type="date" {...form.register('window_end')} />
          </Field>
        </div>
        <div className="row">
          <Field label="Subject (optional)" className="field-main">
            <input placeholder="Auto-filled from date range if left blank" {...form.register('subject')} />
          </Field>
          <Field label="Subtitle (optional)" className="field-main">
            <input placeholder="Weekly Announcements & Meetings" {...form.register('subtitle')} />
          </Field>
        </div>
        <Field label="Did You Know? Note (optional)">
          <textarea rows={2} {...form.register('note')} />
        </Field>
        <div><BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Creating…' : 'Create Digest Draft'}</BusyButton></div>
      </Form>

      {editing && <DigestEditor key={editing.id} digest={editing} audiences={audiences} onSaved={showSaved} onClose={close} onMessage={say} />}

      {digests.length > 0 && (
        <div className="list-grid">
          <strong className="flush">Recent Digests</strong>
          {digests.map((d) => (
            <div key={d.id} className="surface box-pad between">
              <div>
                <div className="cluster">
                  <strong>{d.subject}</strong>
                  <Tag tone={d.status === 'sent' ? 'ok' : 'warn'}>{d.status === 'sent' ? `Sent (${d.recipient_count})` : 'Draft'}</Tag>
                </div>
                <div className="muted subtitle">
                  {d.window_start} – {d.window_end} · Audience: {d.topic}
                  {d.sent_at ? ` · Sent ${formatDate(d.sent_at)}` : ''}
                </div>
              </div>
              <div className="cluster">
                {d.status === 'sent' ? (
                  d.archive_public ? (
                    <a className="btn sm" href={`/api/subscriptions/bulletins/${encodeURIComponent(d.slug)}`} target="_blank" rel="noreferrer">View Archive<span className="sr-only"> (opens in new tab)</span></a>
                  ) : (
                    <span className="muted">Staff only, not in the public archive</span>
                  )
                ) : (
                  <button type="button" className="btn sm" onClick={() => openInstead(() => startEdit(d))}>
                    Edit Draft
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
