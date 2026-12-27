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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import Field from '../../core/Field.jsx';
import type { FormEvent } from 'react';
import { validationError } from '../../core/http.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import SentConfirmation from '../../core/SentConfirmation.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../core/contactPrefill.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import LoadError from '../../core/LoadError.jsx';
import { useLoad } from '../../core/useLoad.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';

/** One thing to be told about, from `/api/subscriptions/topics`. */
interface Topic {
  id: string;
  module_id: string;
  label: string;
  description: string;
}

export default function NotifyMeCard({ t = (k) => k, me = null }: {
  t?: (key: string) => string;
  me?: { email?: string } | null;
}) {
  const [topics, setTopics] = useState<Topic[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [email, setEmail] = useState(() => loadKnownContact(me).email);
  const typed = useRef(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState('');
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    const d = await publicFetch('/api/subscriptions/topics', { ifRefused: { topics: [] } });
    setTopics(Array.isArray(d.topics) ? d.topics : []);
  }, []);
  const { loadError, reload } = useLoad(load);

  // The card is on screen before the server has said who is signed in. Only typing outranks that.
  useLateContact(me, (known) => { if (!typed.current) setEmail(known.email); });

  // My Account links here with `?alerts`.
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (topics.length && new URLSearchParams(location.search).has('alerts')) headingRef.current?.focus();
  }, [topics]);

  if (loadError) return <LoadError what="Email alert sign-up" onRetry={reload} />;

  if (!topics.length) return null;

  function toggleTopic(id: string) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function handleSubscribe(e: FormEvent) {
    e.preventDefault();
    setDone('');
    setError(null);
    if (!selected.length) {
      setError(validationError([{ loc: ['body', 'topics'], msg: 'Please select at least one alert topic.' }]));
      return;
    }
    setBusy(true);
    try {
      const data = await publicFetch('/api/subscriptions/subscribe', {
        body: { email: email.trim(), topics: selected }, fallback: 'Subscription failed',
      });
      saveKnownContact({ email });
      if (data.email_sent === false) {
        setError(data.message || 'The confirmation email could not be sent.');
      } else {
        setDone(data.message || 'Subscribed to alerts.');
        setEmail('');
      }
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <div className="card-band icon-row">
        <ServiceIcon id="alerts" size={20} badge />
        <h2 ref={headingRef} tabIndex={-1} className="card-title">{t('Public Email Alerts')}</h2>
      </div>
      <div>
          <p className="muted small-text gap-below flush-top">
            {t('Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.')}
          </p>
          <form onSubmit={handleSubscribe}>
          <fieldset className="home-fieldset cluster-section">
            <legend className="subheading">{t('Alert topics')}<RequiredMark spoken /></legend>
            {topics.map((tp, i) => (
              <label key={tp.id} className="check">
                <input
                  id={i === 0 ? 'notify-me-topics' : undefined}
                  type="checkbox"
                  checked={selected.includes(tp.id)}
                  onChange={() => toggleTopic(tp.id)}
                />
                <span>{tp.label}</span>
              </label>
            ))}
          </fieldset>
          <div className="row column-narrow">
            <Field label={t('Email address')} className="field-md" required>
              <input
                id="notify-me-email"
                name="email"
                type="email"
                maxLength={EMAIL_LENGTH} autoComplete="email" placeholder={t('Enter your email address…')}
                value={email}
                onChange={(e) => { typed.current = true; setEmail(e.target.value); }}
              />
            </Field>
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? t('Subscribing…') : t('Subscribe')}
            </BusyButton>
          </div>
          <FormError error={error} fields={{ topics: 'notify-me-topics', email: 'notify-me-email' }} />
          </form>
        {done && <SentConfirmation heading={done} />}
      </div>
    </div>
  );
}
