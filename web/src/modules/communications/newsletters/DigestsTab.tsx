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
import FormError from '../../../core/FormError.jsx';
import LiveStatus from '../../../core/LiveStatus.jsx';
import Tag from '../../../core/Tag.jsx';
import { api, formatDate, todayIso } from '../../../core/api.js';
import { listOf, refresh, type Loaded } from '../../../core/loaded.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { counted } from '../../../core/words.js';
import { useEditAddress } from '../../../core/useEditAddress.js';
import { AudiencePicker } from './AudiencePicker.jsx';
import { DigestEditor } from './DigestEditor.jsx';
import { toggleIn } from './types.js';
import type { AudienceData, DigestIssue } from './types.js';
import type { DigestIssueOut, DigestListOut, DigestOut, DigestTestOut } from '../../../core/apiTypes/index.js';

export function DigestsTab({
  audiences,
  list,
  digestError,
  setDigestError,
  showToast,
}: {
  audiences: AudienceData;
  list: Loaded<DigestListOut>;
  digestError: unknown;
  setDigestError: (err: unknown) => void;
  showToast: ShowToast;
}) {
  const digests = listOf(list.data?.digests);
  const [editing, setEditing] = useState<DigestIssue | null>(null);
  const [digestAudiences, setDigestAudiences] = useState<string[]>([]);
  const [digestMsg, setDigestMsg] = useState('');
  const [busy, setBusy] = useState<'build' | 'save' | 'test' | 'send' | null>(null);
  const today = todayIso();
  const [windowStart, setWindowStart] = useState(today);
  const [windowEnd, setWindowEnd] = useState(today);
  const [newSubject, setNewSubject] = useState('');
  const [newSubtitle, setNewSubtitle] = useState('');
  const [newNote, setNewNote] = useState('');

  function startEdit(d: DigestIssue) {
    setEditing(d);
    setDigestAudiences((d.topic || 'all').split(',').map((x) => x.trim()).filter(Boolean));
  }

  useEditAddress('digest', {
    rows: digests.filter((d) => d.status !== 'sent'), editingId: editing?.id, open: startEdit, close: () => setEditing(null),
  });

  /** Its form is in its row of the list, so the row has to be there at once. */
  async function showSaved(saved: DigestIssueOut) {
    startEdit(saved);
    if (list.data) list.change((now) => ({ ...now, digests: now.digests.some((d) => d.id === saved.id) ? now.digests.map((d) => (d.id === saved.id ? saved : d)) : [saved, ...now.digests] }));
    else await list.reload();
  }

  /** Says so when nobody is chosen. An empty list is never sent: the server takes it to mean every subscriber. */
  function someoneChosen() {
    if (digestAudiences.length) return true;
    setDigestError(new Error('Select at least one mailing list or DocketHall group.'));
    return false;
  }

  async function handleBuildDigest(e: React.FormEvent) {
    e.preventDefault();
    if (!someoneChosen()) return;
    setBusy('build');
    setDigestError(null);
    setDigestMsg('');
    try {
      const created = await api<DigestIssueOut>('/api/communications/newsletters/digests/build', {
        method: 'POST',
        body: JSON.stringify({
          window_start: windowStart,
          window_end: windowEnd,
          topic: digestAudiences.join(','),
          subject: newSubject.trim(),
          subtitle: newSubtitle.trim(),
          note: newNote.trim(),
        }),
      });
      await showSaved(created);
      setNewSubject('');
      setNewSubtitle('');
      setNewNote('');
      const ok = `Created digest draft "${created.subject}".`;
      setDigestMsg(ok);
      showToast(ok, 'ok');
    } catch (err) {
      setDigestError(err);
    } finally {
      setBusy(null);
    }
  }

  async function runAction(kind: 'save' | 'test' | 'send', fn: () => Promise<string>) {
    setBusy(kind);
    setDigestError(null);
    setDigestMsg('');
    try {
      const ok = await fn();
      setDigestMsg(ok);
      showToast(ok, 'ok');
    } catch (err) {
      setDigestError(err);
    } finally {
      setBusy(null);
    }
  }

  const handleSaveDigest = () => editing && someoneChosen() && runAction('save', async () => {
    const updated = await api<DigestIssueOut>(`/api/communications/newsletters/digests/${editing.id}`, {
      method: 'PUT',
      body: JSON.stringify({ subject: editing.subject, subtitle: editing.subtitle, topic: digestAudiences.join(','), sections: editing.sections }),
    });
    await showSaved(updated);
    return 'Draft saved.';
  });

  const handleTestDigest = () => editing && runAction('test', async () => {
    const res = await api<DigestTestOut>(`/api/communications/newsletters/digests/${editing.id}/test`, { method: 'POST' });
    return `Test digest sent to ${res.sent_to}.`;
  });

  const handleSendDigest = () => editing && runAction('send', async () => {
    const res = await api<DigestOut>(`/api/communications/newsletters/digests/${editing.id}/send`, { method: 'POST' });
    setEditing(null);
    await refresh('/api/communications/newsletters');
    return `Digest queued for ${counted(res.recipient_count, 'recipient')}.`;
  });

  return (
    <div className="card list-grid">
      <div>
        <h2 className="flush">Weekly Digest Builder &amp; Archive</h2>
        <p className="muted subtitle">
          Compose branded HTML newsletters with Announcements, Events, Meetings, and Notes, send a test preview to yourself, and publish to the public archive.
        </p>
      </div>
      <FormError error={digestError} />
      <LiveStatus className="ok-msg">{digestMsg}</LiveStatus>

      <form onSubmit={handleBuildDigest} className="surface box-pad list-grid">
        <strong className="flush">Create New Digest Draft</strong>
        <AudiencePicker audiences={audiences} selected={digestAudiences} onToggle={(id) => setDigestAudiences((prev) => toggleIn(prev, id))} />
        <div className="row">
          <Field label="Start Date" required>
            <input type="date" value={windowStart} onChange={(e) => setWindowStart(e.target.value)} />
          </Field>
          <Field label="End Date" required>
            <input type="date" value={windowEnd} onChange={(e) => setWindowEnd(e.target.value)} />
          </Field>
        </div>
        <div className="row">
          <Field label="Subject (optional)" className="field-main">
            <input placeholder="Auto-filled from date range if left blank" value={newSubject} onChange={(e) => setNewSubject(e.target.value)} />
          </Field>
          <Field label="Subtitle (optional)" className="field-main">
            <input placeholder="Weekly Announcements & Meetings" value={newSubtitle} onChange={(e) => setNewSubtitle(e.target.value)} />
          </Field>
        </div>
        <Field label="Did You Know? Note (optional)">
          <textarea rows={2} value={newNote} onChange={(e) => setNewNote(e.target.value)} />
        </Field>
        <div><BusyButton type="submit" className="btn sm primary" busy={busy === 'build'}>{busy === 'build' ? 'Creating…' : 'Create Digest Draft'}</BusyButton></div>
      </form>

      {editing && editing.status !== 'sent' && (
        <DigestEditor
          editing={editing}
          setEditing={setEditing}
          audiences={audiences}
          digestAudiences={digestAudiences}
          setDigestAudiences={setDigestAudiences}
          busy={busy}
          onSave={handleSaveDigest}
          onTest={handleTestDigest}
          onSend={handleSendDigest}
        />
      )}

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
                  <button type="button" className="btn sm" onClick={() => startEdit(d)}>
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
