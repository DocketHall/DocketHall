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

import React, { useEffect, useState } from 'react';
import { formatApiError } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { publicRequest, publicOptionalData } from '../../core/publicRequest.js';
import MissingPart from './MissingPart.jsx';

export default function NotifyMeCard({ t = (k) => k }) {
  const initialContact = loadKnownContact();
  const [topics, setTopics] = useState([]);
  const [selected, setSelected] = useState([]);
  const [email, setEmail] = useState(initialContact.email);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });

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

  if (failed) return <MissingPart>Email alert sign-up could not be loaded.</MissingPart>;

  if (!topics.length) return null;

  function toggleTopic(id) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function handleSubscribe(e) {
    e.preventDefault();
    setMsg({ text: '', isError: false });
    if (!selected.length) {
      setMsg({ text: 'Please select at least one alert topic.', isError: true });
      return;
    }
    setBusy(true);
    try {
      const r = await publicRequest('/api/subscriptions/subscribe', {
        method: 'POST',
        json: { email: email.trim(), topics: selected },
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(data, 'Subscription failed'));
      saveKnownContact({ email });
      const sent = data.email_sent !== false;
      setMsg({ text: data.message || 'Subscribed to alerts.', isError: !sent });
      if (sent) setEmail('');
    } catch (err) {
      setMsg({ text: err.message, isError: true });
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
          <fieldset className="u-border-0 u-p-0 u-m-0-0-p75rem">
            <legend className="sr-only">{t('Alert topics')}</legend>
            <div className="u-display-flex u-wrap-wrap u-gap-p5rem-1p25rem">
              {topics.map((tp) => (
                <label key={tp.id} className="u-display-inline-flex u-items-center u-gap-40 u-minh-24px u-p-2px-0 u-fs-90 u-cursor-pointer">
                  <input
                    type="checkbox"
                    className="u-w-auto"
                    checked={selected.includes(tp.id)}
                    onChange={() => toggleTopic(tp.id)}
                  />
                  <span>{tp.label}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <form onSubmit={handleSubscribe} className="u-display-flex u-wrap-wrap u-gap-50 u-items-flex-end u-maxw-680px">
            <div className="field u-grow u-minw-min-100pct-200px">
              <label htmlFor="notify-me-email">{t('Email address')} *</label>
              <input
                id="notify-me-email"
                type="email"
                autoComplete="email"
                required
                placeholder={t('Enter your email address…')}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? t('Subscribing…') : t('Subscribe')}
            </BusyButton>
          </form>
          {msg.text && (
            <div className={`${msg.isError ? 'error-msg' : 'ok-msg'} u-mt-60`} role={msg.isError ? 'alert' : 'status'}>
              {msg.text}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
