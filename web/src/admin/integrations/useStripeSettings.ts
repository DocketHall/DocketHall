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

import { useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { useRecordEdits } from '../../core/recordForm.js';
import type { ShowToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import type { StripeConfig } from './types.js';
import type { StripeSettingsOut } from '../../core/apiTypes/index.js';

/** The saved status once Stripe says it does not know the key (api/app/stripe_api.py). */
export const KEY_REJECTED = 'Stripe rejected the secret key';

const formOf = (cfg?: StripeConfig) => ({
  secretKey: '',
  webhookSecret: '',
  currency: cfg?.currency || 'usd',
  extUrl: cfg?.external_payment_url || '',
  enabled: Boolean(cfg?.has_secret_key && cfg.enabled),
});

/** The saved Stripe settings and the form that changes them. */
export function useStripeSettings(showToast: ShowToast) {
  const loaded = useApi<StripeSettingsOut>('/api/payments/admin/stripe', { fallback: 'Request failed.' });
  const cfg = loaded.data;
  const edits = useRecordEdits('stripe', formOf(cfg));
  const form = edits.values;
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState<unknown>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg('');
    setError(null);
    try {
      const payload: Record<string, string | boolean> = {
        publishable_key: (cfg?.publishable_key || '').trim(),
        currency: form.currency.trim() || 'usd',
        external_payment_url: form.extUrl.trim(),
        enabled: form.enabled,
        // Also with the key field blank, so that the saved key is checked again.
        validate_key: true,
      };
      if (form.secretKey.trim()) payload.secret_key = form.secretKey.trim();
      if (form.webhookSecret.trim()) payload.webhook_secret = form.webhookSecret.trim();
      const updated = await api<StripeSettingsOut>('/api/payments/admin/stripe', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      loaded.change(() => updated);
      edits.markSaved(form);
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

  return { cfg, form, type: edits.setValues, busy, msg, error, loadError: loaded.error, load: loaded.reload, handleSave };
}

export type StripeSettings = ReturnType<typeof useStripeSettings>;
