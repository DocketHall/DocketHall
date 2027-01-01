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
import RequiredMark from '../../../../core/RequiredMark.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import { useAppForm } from '../../../../core/form.js';
import { publicFetch } from '../../../../core/publicFetch.js';
import SentConfirmation from '../../../../core/SentConfirmation.jsx';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';
import type { SubscribeOut } from '../../../../core/apiTypes/index.js';

export default function SubscribeForm() {
  const [confirmation, setConfirmation] = useState('');
  const form = useAppForm({
    values: { email: '' },
    blankAfter: true,
    send: async ({ email }) => {
      setConfirmation('');
      const answer = await publicFetch<SubscribeOut>('/api/subscriptions/subscribe', { body: { email: email.trim(), topics: ['blog'] } });
      const message = answer.message || 'Subscribed to blog email alerts.';
      if (answer.email_sent === false) throw new Error(message);
      return message;
    },
    done: setConfirmation,
  });
  return (
    <Form of={form} className="surface box-pad gap-below">
      <div className="row inline-row">
        <label className="labelled-field">
          <span>Enter your email for new blog post alerts<RequiredMark /></span>
          <input
            type="email"
            maxLength={EMAIL_LENGTH}
            autoComplete="email"
            required
            className="field-lg"
            {...form.register('email')}
          />
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Subscribing…' : 'Subscribe'}
        </BusyButton>
      </div>
      {confirmation && <SentConfirmation heading={confirmation} />}
    </Form>
  );
}
