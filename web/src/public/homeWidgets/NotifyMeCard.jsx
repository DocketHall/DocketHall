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
import { ApiError, formatApiError } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { publicRequest, publicOptionalData } from '../../core/publicRequest.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import MissingPart from './MissingPart.jsx';

/** @param {{ t?: (key: string) => string, me?: { email?: string } | null }} props */
export default function NotifyMeCard({ t = (k) => k, me = null }) {
  const [topics, setTopics] = useState([]);
  const [selected, setSelected] = useState([]);
  const [email, setEmail] = useState(() => loadKnownContact(me).email);
  const typed = useRef(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState('');
  const [error, setError] = useState(/** @type {any} */ (null));
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    publicOptionalData('/api/subscriptions/topics', { topics: [] })
      .then((d) => {
        setTopics(Array.isArray(d.topics) ? d.topics : []);
      })
      .catch(() => setFailed(true));
  }, []);

  // The card is on screen before the server has said who is signed in. Only typing outranks that.
  useEffect(() => {
    if (me?.email && !typed.current) setEmail(me.email);
  }, [me?.email]);

  if (failed) return <MissingPart>Email alert sign-up could not be loaded.</MissingPart>;

  if (!topics.length) return null;

  function toggleTopic(id) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function handleSubscribe(e) {
    e.preventDefault();
    setDone('');
    setError(null);
    if (!selected.length) {
      setError(validationError([{ loc: ['body', 'topics'], msg: 'Please select at least one alert topic.' }]));
      return;
    }
    setBusy(true);
    try {
      const r = await publicRequest('/api/subscriptions/subscribe', {
        method: 'POST',
        json: { email: email.trim(), topics: selected },
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new ApiError(formatApiError(data, 'Subscription failed'), r.status, data?.detail);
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
      <div className="card-band u-display-flex u-items-center u-gap-65">
        <ServiceIcon id="alerts" size={20} badge />
        <h2 className="u-fs-110">{t('Public Email Alerts')}</h2>
      </div>
      <div className="u-display-flex u-justify-space-between u-items-flex-start u-wrap-wrap u-gap-100">
        <div className="u-grow u-minw-min-100pct-260px">
          <p className="muted u-m-0-0-p75rem u-fs-90">
            {t('Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.')}
          </p>
          <form onSubmit={handleSubscribe}>
          <fieldset className="alert-topics">
            <legend>{t('Alert topics')}<RequiredMark /></legend>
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
          <div className="u-display-flex u-wrap-wrap u-gap-50 u-items-flex-end u-maxw-680px">
            <div className="field u-grow u-minw-min-100pct-200px">
              <label htmlFor="notify-me-email">{t('Email address')} *</label>
              <input
                id="notify-me-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                placeholder={t('Enter your email address…')}
                value={email}
                onChange={(e) => { typed.current = true; setEmail(e.target.value); }}
              />
            </div>
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? t('Subscribing…') : t('Subscribe')}
            </BusyButton>
          </div>
          <FormError error={error} fields={{ topics: 'notify-me-topics', email: 'notify-me-email' }} />
          </form>
          <LiveStatus className="ok-msg u-mt-60">{done}</LiveStatus>
        </div>
      </div>
    </div>
  );
}
