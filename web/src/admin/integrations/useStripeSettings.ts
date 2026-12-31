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

import { useCallback, useEffect, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { StripeConfig } from './types.js';
import type { StripeSettingsOut } from '../../core/apiTypes/index.js';

/** The saved status once Stripe says it does not know the key (api/app/stripe_api.py). */
export const KEY_REJECTED = 'Stripe rejected the secret key';

/** The saved Stripe settings and the form that changes them. */
export function useStripeSettings(showToast: ShowToast) {
  const [cfg, setCfg] = useState<StripeConfig | null>(null);
  const [secretKey, setSecretKey] = useState('');
  const [pubKey, setPubKey] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [currency, setCurrency] = useState('usd');
  const [extUrl, setExtUrl] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState<unknown>(null);

  const [loadError, setLoadError] = useState('');

  const load = useCallback(() => {
    setLoadError('');
    api<StripeSettingsOut>('/api/payments/admin/stripe')
      .then((d) => {
        setCfg(d);
        setPubKey(d.publishable_key || '');
        setCurrency(d.currency || 'usd');
        setExtUrl(d.external_payment_url || '');
        setEnabled(Boolean(d.has_secret_key && d.enabled));
      })
      .catch((err) => setLoadError(err.message || 'Request failed.'));
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg('');
    setError(null);
    try {
      const payload: Record<string, string | boolean> = {
        publishable_key: pubKey.trim(),
        currency: currency.trim() || 'usd',
        external_payment_url: extUrl.trim(),
        enabled,
        // Also with the key field blank, so that the saved key is checked again.
        validate_key: true,
      };
      if (secretKey.trim()) payload.secret_key = secretKey.trim();
      if (webhookSecret.trim()) payload.webhook_secret = webhookSecret.trim();
      const updated = await api<StripeSettingsOut>('/api/payments/admin/stripe', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setCfg(updated);
      setSecretKey('');
      setWebhookSecret('');
      const okText = updated.last_status || 'Stripe settings saved';
      if (okText === KEY_REJECTED) {
        setError(new Error(`${KEY_REJECTED}. Enter a new secret key.`));
        return;
      }
      setMsg(okText);
      showToast(okText, 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return {
    cfg, secretKey, setSecretKey, pubKey, webhookSecret, setWebhookSecret, currency, setCurrency,
    extUrl, setExtUrl, enabled, setEnabled, busy, msg, error, loadError, load, handleSave,
  };
}

export type StripeSettings = ReturnType<typeof useStripeSettings>;
