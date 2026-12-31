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
import { api } from '../../../core/api.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { counted } from '../../../core/words.js';
import { AudiencePicker } from './AudiencePicker.jsx';
import { toggleIn } from './types.js';
import type { AudienceData } from './types.js';
import type { MailQueuedOut } from '../../../core/apiTypes/index.js';

export function SendEmailTab({
  audiences,
  showToast,
}: {
  audiences: AudienceData;
  showToast: ShowToast;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [linkPath, setLinkPath] = useState('');
  const [sending, setSending] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState<unknown>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selected.length) {
      setError(new Error('Select at least one mailing list or DocketHall group.'));
      return;
    }
    setSending(true);
    setError(null);
    setMsg('');
    try {
      const res = await api<MailQueuedOut>('/api/communications/newsletters/send', {
        method: 'POST',
        body: JSON.stringify({
          audiences: selected,
          subject: subject.trim(),
          body: body.trim(),
          link_path: linkPath.trim(),
        }),
      });
      const ok = `Email queued for ${counted(res.recipient_count, 'recipient')}.`;
      setMsg(ok);
      showToast(ok, 'ok');
      setSubject('');
      setBody('');
      setLinkPath('');
    } catch (err) {
      setError(err);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="card">
      <h2 className="flush">Email Lists &amp; DocketHall Groups</h2>
      <p className="muted subtitle gap-below">
        Pick one or more mailing lists and/or DocketHall groups. If someone appears in multiple selections, they receive only one email.
      </p>
      <form onSubmit={handleSubmit} className="list-grid">
        <FormError error={error} fields={{ subject: 'nl-subj', body: 'nl-body', link_path: 'nl-link' }} />
        <AudiencePicker
          audiences={audiences}
          selected={selected}
          onToggle={(id) => setSelected((prev) => toggleIn(prev, id))}
        />
        <Field label="Subject" required>
          <input id="nl-subj" placeholder="e.g. Important City Hall Update" value={subject} onChange={(e) => setSubject(e.target.value)} />
        </Field>
        <Field label="Message" required>
          <textarea id="nl-body" rows={5} placeholder="Write your message..." value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <Field label="Optional Link URL or Path (e.g. /#notices or https://...)">
          <input id="nl-link" placeholder="/#notices" value={linkPath} onChange={(e) => setLinkPath(e.target.value)} />
        </Field>
        <div>
          <BusyButton type="submit" className="btn sm primary" busy={sending}>
            {sending ? 'Sending…' : 'Send Email'}
          </BusyButton>
        </div>
        <LiveStatus className="ok-msg">{msg}</LiveStatus>
      </form>
    </div>
  );
}
