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

import React from 'react';
import Tag from '../../core/Tag.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import SettingsLoadError from './SettingsLoadError.jsx';
import StripeSecretFields from './StripeSecretFields.jsx';
import { KEY_REJECTED, useStripeSettings } from './useStripeSettings.js';
import type { ShowToast } from '../../core/toast.jsx';

export function StripePaymentsCard({ showToast }: { showToast: ShowToast }) {
  const stripe = useStripeSettings(showToast);
  const { cfg, extUrl, setExtUrl, enabled, setEnabled, busy, msg, error, loadError, load, handleSave } = stripe;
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

      <SettingsLoadError message={loadError} onRetry={load} />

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

      <form onSubmit={handleSave} className="stack">
        <FormError error={error} fields={{ secret_key: 'stripe-sk', currency: 'stripe-cur', webhook_secret: 'stripe-wh', external_payment_url: 'stripe-ext-url' }} />
        <StripeSecretFields stripe={stripe} />

        <div className="field">
          <label htmlFor="stripe-ext-url">External Payment Portal URL (CPTeller / Hosted Checkout, optional)</label>
          <input
            id="stripe-ext-url"
            type="url"
            placeholder="https://secure.cpteller.com/terminal/portal/?op=..."
            value={extUrl}
            onChange={(e) => setExtUrl(e.target.value)}
          />
          <span className="muted small-text">
            Used for permits, utility bills, citations, and reservations when Stripe Checkout is not enabled. CPTeller URLs are automatically pre-filled.
          </span>
        </div>

        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
          />
          <span>Enable Stripe online payments for Permits and Facility Rentals</span>
        </label>

        <div>
          <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
            {busy ? 'Validating…' : 'Save & Validate Stripe'}
          </BusyButton>
        </div>
        <LiveStatus className="ok-msg">{msg}</LiveStatus>
      </form>
    </div>
  );
}
