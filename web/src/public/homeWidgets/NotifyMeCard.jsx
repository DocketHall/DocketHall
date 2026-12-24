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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { publicRequest, publicOptionalData } from '../../core/publicRequest.js';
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
        const list = Array.isArray(d.topics) ? d.topics : [];
        setTopics(list);
        setSelected(list.map((t) => t.id));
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
      setError(new ApiError('Please select at least one alert topic.', 0, [{ loc: ['body', 'topics'] }]));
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
      <div className="card-band" style={{ display: 'flex', alignItems: 'center', gap: '.65rem' }}>
        <ServiceIcon id="alerts" size={20} badge />
        <h2 style={{ fontSize: '1.1rem' }}>{t('Public Email Alerts')}</h2>
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ flex: 1, minWidth: 'min(100%, 260px)' }}>
          <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.9rem' }}>
            {t('Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.')}
          </p>
          <form onSubmit={handleSubscribe} style={{ display: 'flex', flexWrap: 'wrap', gap: '.5rem', alignItems: 'flex-end', maxWidth: 680 }}>
            <fieldset style={{ border: 0, padding: 0, margin: '0 0 .25rem', flexBasis: '100%' }}>
              <legend className="sr-only">{t('Alert topics')}</legend>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.5rem 1.25rem' }}>
                {topics.map((tp, i) => (
                  <label key={tp.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', minHeight: 24, padding: '2px 0', fontSize: '.9rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      name={i === 0 ? 'topics' : undefined}
                      style={{ width: 24, height: 24, margin: 0, flexShrink: 0 }}
                      checked={selected.includes(tp.id)}
                      onChange={() => toggleTopic(tp.id)}
                    />
                    <span>{tp.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="field" style={{ flex: 1, minWidth: 'min(100%, 200px)' }}>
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
            <div style={{ flexBasis: '100%' }}>
              <FormError error={error} />
            </div>
          </form>
          <LiveStatus className="ok-msg" style={{ marginTop: '.6rem' }}>{done}</LiveStatus>
        </div>
      </div>
    </div>
  );
}
