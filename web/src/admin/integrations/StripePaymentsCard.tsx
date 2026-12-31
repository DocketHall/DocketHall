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
import Tag from '../../core/Tag.jsx';
import { api } from '../../core/api.js';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { AppForm } from '../../core/form.js';
import { useApi } from '../../core/useApi.js';
import SettingsLoadError from './SettingsLoadError.jsx';
import StripeSecretFields from './StripeSecretFields.jsx';
import type { StripeConfig } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { StripeSettingsOut } from '../../core/apiTypes/index.js';

const PATH = '/api/payments/admin/stripe';

/** The saved status once Stripe says it does not know the key (api/app/stripe_api.py). */
const KEY_REJECTED = 'Stripe rejected the secret key';

const formOf = (cfg?: StripeConfig) => ({
  secret_key: '',
  webhook_secret: '',
  currency: cfg?.currency || 'usd',
  external_payment_url: cfg?.external_payment_url || '',
  enabled: Boolean(cfg?.has_secret_key && cfg.enabled),
});

export type StripeForm = AppForm<ReturnType<typeof formOf>>;

export function StripePaymentsCard({ showToast }: { showToast: ShowToast }) {
  const { data: cfg, error: loadError, reload, change } = useApi<StripeSettingsOut>(PATH, { fallback: 'Request failed.' });
  const [msg, setMsg] = useState('');
  const form = useAppForm({
    values: formOf(cfg),
    blankAfter: true, // the keys are not left on the page
    send: (values) => {
      setMsg('');
      return api<StripeSettingsOut>(PATH, {
        method: 'PUT',
        body: JSON.stringify({
          publishable_key: (cfg?.publishable_key || '').trim(),
          currency: values.currency.trim() || 'usd',
          external_payment_url: values.external_payment_url.trim(),
          enabled: values.enabled,
          // Also with the key field blank, so that the saved key is checked again.
          validate_key: true,
          secret_key: values.secret_key.trim() || undefined,
          webhook_secret: values.webhook_secret.trim() || undefined,
        }),
      });
    },
    done: (updated) => {
      change(() => updated);
      const okText = updated.last_status || 'Stripe settings saved';
      if (okText === KEY_REJECTED) throw new Error(`${KEY_REJECTED}. Enter a new secret key.`);
      setMsg(okText);
      showToast(okText, 'ok');
    },
  });
  const on = Boolean(cfg?.enabled && cfg.has_secret_key);
  const rejected = cfg?.last_status === KEY_REJECTED;
  const unconfirmed = on && (rejected || !cfg?.validated_at);

  return (
    <div className="card">
      <div className="between wraps-row">
        <div>
          <h2 className="flush">Online Payments (Stripe Checkout)</h2>
          <p className="muted subtitle">
            Allow applicants and residents to pay permit fees and hall rental fees online via Stripe.
          </p>
        </div>
        {cfg && (
          <Tag tone={on && !unconfirmed ? 'ok' : 'danger'}>
            {!on ? 'Not Configured' : unconfirmed ? 'Key Not Confirmed' : 'Enabled'}
          </Tag>
        )}
      </div>

      <SettingsLoadError message={loadError} onRetry={reload} />

      {unconfirmed && (
        <div className="error-msg" role="alert">
          {rejected
            ? 'Stripe rejected the secret key, so residents are not offered card payment. Enter a new secret key and save.'
            : 'Stripe has not confirmed this secret key, so card payments may fail. Select Save & Validate Stripe to check it.'}
        </div>
      )}

      {cfg?.last_status && (
        <div className="muted small-text gap-below">
          Status: {cfg.last_status}{cfg.secret_key_masked ? ` · Key: ${cfg.secret_key_masked}` : ''}
        </div>
      )}

      <Form of={form} className="stack">
        <StripeSecretFields form={form} cfg={cfg} />

        <div className="field">
          <label htmlFor="stripe-ext-url">External Payment Portal URL (CPTeller / Hosted Checkout, optional)</label>
          <input
            id="stripe-ext-url"
            type="url"
            placeholder="https://secure.cpteller.com/terminal/portal/?op=..."
            {...form.register('external_payment_url')}
          />
          <span className="muted small-text">
            Used for permits, utility bills, citations, and reservations when Stripe Checkout is not enabled. CPTeller URLs are automatically pre-filled.
          </span>
        </div>

        <label className="check-option">
          <input type="checkbox" className="keep-size" {...form.register('enabled')} />
          <span>Enable Stripe online payments for Permits and Facility Rentals</span>
        </label>

        <div>
          <BusyButton type="submit" className="btn primary" busy={form.busy || !cfg}>
            {form.busy ? 'Validating…' : 'Save & Validate Stripe'}
          </BusyButton>
        </div>
        <LiveStatus className="ok-msg">{msg}</LiveStatus>
      </Form>
    </div>
  );
}
