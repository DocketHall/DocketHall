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
import Field from '../../core/Field.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { api } from '../../core/api.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { SubscriptionTopic } from './types.js';
import { counted } from '../../core/words.js';
import type { MailQueuedOut } from '../../core/apiTypes/index.js';

interface BulletinComposerProps {
  topics: SubscriptionTopic[];
  userCount?: number;
  showToast: ShowToast;
}

export function BulletinComposer({ topics, userCount, showToast }: BulletinComposerProps) {
  const [topic, setTopic] = useState('all');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [linkPath, setLinkPath] = useState('');
  const [sending, setSending] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState<unknown>(null);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setMsg('');
    setError(null);
    try {
      const res = await api<MailQueuedOut>('/api/subscriptions/bulletin', {
        method: 'POST',
        body: JSON.stringify({
          topic,
          subject: subject.trim(),
          body: body.trim(),
          link_path: linkPath.trim(),
        }),
      });
      const who = topic === 'users' ? 'user' : 'subscriber';
      const ok = `Bulletin queued for ${counted(res.recipient_count, who)}.`;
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
  };

  return (
    <details className="surface box-pad gap-below">
      <summary className="disclosure">
        Send Email Bulletin / Newsletter to Subscribers
      </summary>
      <form onSubmit={handleSend} className="list-grid gap-above">
        <FormError error={error} fields={{ topic: 'bul-topic', subject: 'bul-subj', body: 'bul-body', link_path: 'bul-link' }} />
        <div className="row">
          <div className="field field-md">
            <label htmlFor="bul-topic">Audience</label>
            <select id="bul-topic" value={topic} onChange={(e) => setTopic(e.target.value)}>
              <option value="all">All Active Subscribers</option>
              <option value="users">All Active DocketHall Users{typeof userCount === 'number' ? ` (${userCount})` : ''}</option>
              {topics.map((t) => (
                <option key={t.id} value={t.id}>{t.label}</option>
              ))}
            </select>
          </div>
          <Field label="Subject" className="field-main" required>
            <input id="bul-subj" placeholder="e.g. November City Newsletter & Snow Plow Reminder" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </Field>
        </div>
        <Field label="Message" required>
          <textarea id="bul-body" rows={4} placeholder="Write your city update or announcement..." value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <div className="field">
          <label htmlFor="bul-link">Optional Link URL or Path (e.g. /#notices or https://...)</label>
          <input id="bul-link" placeholder="/#notices" value={linkPath} onChange={(e) => setLinkPath(e.target.value)} />
        </div>
        <div>
          <BusyButton type="submit" className="btn sm primary" busy={sending}>
            {sending ? 'Sending…' : 'Send Email Bulletin'}
          </BusyButton>
        </div>
        <LiveStatus className="ok-msg">{msg}</LiveStatus>
      </form>
    </details>
  );
}
