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

import React, { useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import Field from '../../core/Field.jsx';
import { validationError } from '../../core/http.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import SentConfirmation from '../../core/SentConfirmation.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../core/contactPrefill.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import LoadError from '../../core/LoadError.jsx';
import { listOf } from '../../core/loaded.js';
import { usePublicApi } from '../../core/usePublicApi.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';
import type { SubscribeOut, TopicsOut } from '../../core/apiTypes/index.js';

export default function NotifyMeCard({ me = null }: {
  me?: { email?: string } | null;
}) {
  const [contact, setContact] = useState(() => loadKnownContact(me).email);
  const [topics, setTopics] = useState<string[]>([]);
  const [done, setDone] = useState('');
  // The card is on screen before the server has said who is signed in. Only typing outranks that.
  useLateContact(me, (known) => setContact(known.email));
  const form = useAppForm({
    // After a sign-up the topics stay chosen, for another address.
    values: { email: contact, topics },
    blankAfter: true,
    send: async (values) => {
      setDone('');
      if (!values.topics.length) throw validationError([{ loc: ['body', 'topics'], msg: 'Please select at least one alert topic.' }]);
      const answer = await publicFetch<SubscribeOut>('/api/subscriptions/subscribe', {
        body: { email: values.email.trim(), topics: values.topics }, fallback: 'Subscription failed',
      });
      saveKnownContact({ email: values.email });
      if (answer.email_sent === false) throw new Error(answer.message || 'The confirmation email could not be sent.');
      return answer;
    },
    done: (answer, values) => {
      setDone(answer.message || 'Subscribed to alerts.');
      setContact('');
      setTopics(values.topics);
    },
  });

  const { data, error: loadError, reload } = usePublicApi<TopicsOut>('/api/subscriptions/topics', { ifRefused: { topics: [] } });
  const offered = listOf(data?.topics);

  // My Account links here with `?alerts`.
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (offered.length && new URLSearchParams(location.search).has('alerts')) headingRef.current?.focus();
  }, [offered.length]);

  if (loadError && !data) return <LoadError what="Email alert sign-up" onRetry={reload} />;

  if (!offered.length) return null;

  return (
    <div className="card">
      <div className="card-band icon-row">
        <ServiceIcon id="alerts" size={20} badge />
        <h2 ref={headingRef} tabIndex={-1} className="card-title">Public Email Alerts</h2>
      </div>
      <div>
          <p className="muted small-text gap-below flush-top">
            Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.
          </p>
          <Form of={form} fields={{ topics: 'notify-me-topics' }}>
          <fieldset className="home-fieldset cluster-section">
            <legend className="subheading">Alert topics<RequiredMark spoken /></legend>
            {offered.map((tp, i) => (
              <label key={tp.id} className="check">
                <input
                  id={i === 0 ? 'notify-me-topics' : undefined}
                  type="checkbox"
                  value={tp.id}
                  {...form.register('topics')}
                />
                <span>{tp.label}</span>
              </label>
            ))}
          </fieldset>
          <div className="row column-narrow">
            <Field label="Email address" className="field-md" required>
              <input
                id="notify-me-email"
                type="email"
                maxLength={EMAIL_LENGTH} autoComplete="email" placeholder="Enter your email address…"
                {...form.register('email')}
              />
            </Field>
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Subscribing…' : 'Subscribe'}
            </BusyButton>
          </div>
          </Form>
        {done && <SentConfirmation heading={done} />}
      </div>
    </div>
  );
}
