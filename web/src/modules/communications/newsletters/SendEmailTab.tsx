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
import LiveStatus from '../../../core/LiveStatus.jsx';
import { api } from '../../../core/api.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { counted } from '../../../core/words.js';
import { AudiencePicker } from './AudiencePicker.jsx';
import { someoneIn, toggleIn } from './types.js';
import type { AudienceData } from './types.js';
import type { MailQueuedOut } from '../../../core/apiTypes/index.js';

export function SendEmailTab({
  audiences,
  showToast,
}: {
  audiences: AudienceData;
  showToast: ShowToast;
}) {
  const [blank, setBlank] = useState({ audiences: [] as string[], subject: '', body: '', link_path: '' });
  const [msg, setMsg] = useState('');
  const form = useAppForm({
    values: blank,
    blankAfter: true,
    send: (values) => {
      setMsg('');
      return api<MailQueuedOut>('/api/communications/newsletters/send', {
        method: 'POST',
        body: JSON.stringify({
          audiences: someoneIn(values.audiences),
          subject: values.subject.trim(),
          body: values.body.trim(),
          link_path: values.link_path.trim(),
        }),
      });
    },
    done: (res, { audiences: chosen }) => {
      const ok = `Email queued for ${counted(res.recipient_count, 'recipient')}.`;
      setMsg(ok);
      showToast(ok, 'ok');
      // The next email often goes to the same people.
      setBlank((now) => ({ ...now, audiences: chosen }));
    },
  });
  const selected = useWatch({ control: form.control, name: 'audiences' });

  return (
    <div className="card">
      <h2 className="flush">Email Lists &amp; DocketHall Groups</h2>
      <p className="muted subtitle gap-below">
        Pick one or more mailing lists and/or DocketHall groups. If someone appears in multiple selections, they receive only one email.
      </p>
      <Form of={form} className="list-grid">
        <AudiencePicker
          audiences={audiences}
          selected={selected}
          onToggle={(id) => form.set('audiences', toggleIn(selected, id))}
        />
        <Field label="Subject" required>
          <input id="nl-subj" placeholder="e.g. Important City Hall Update" {...form.register('subject')} />
        </Field>
        <Field label="Message" required>
          <textarea id="nl-body" rows={5} placeholder="Write your message..." {...form.register('body')} />
        </Field>
        <Field label="Optional Link URL or Path (e.g. /#notices or https://...)">
          <input id="nl-link" placeholder="/#notices" {...form.register('link_path')} />
        </Field>
        <div>
          <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
            {form.busy ? 'Sending…' : 'Send Email'}
          </BusyButton>
        </div>
        <LiveStatus className="ok-msg">{msg}</LiveStatus>
      </Form>
    </div>
  );
}
