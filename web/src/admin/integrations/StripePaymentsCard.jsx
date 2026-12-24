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
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import SettingsLoadError from './SettingsLoadError.jsx';
import StripeSecretFields from './StripeSecretFields.jsx';
import { useStripeSettings } from './useStripeSettings.js';

export function StripePaymentsCard({ showToast }) {
  const stripe = useStripeSettings(showToast);
  const { cfg, extUrl, setExtUrl, enabled, setEnabled, busy, msg, error, loadError, load, handleSave } = stripe;

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.6rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Online Payments (Stripe Checkout)</h2>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
            Allow applicants and residents to pay permit fees and hall rental fees online via Stripe.
          </p>
        </div>
        {cfg && (
          <span className={`badge ${cfg.enabled && cfg.has_secret_key ? 'active' : 'disabled'}`}>
            {cfg.enabled && cfg.has_secret_key ? 'Enabled' : 'Not Configured'}
          </span>
        )}
      </div>

      <SettingsLoadError message={loadError} onRetry={load} />

      {cfg?.last_status && (
        <div className="muted" style={{ fontSize: '.82rem', marginBottom: '.65rem' }}>
          Status: {cfg.last_status}{cfg.secret_key_masked ? ` · Key: ${cfg.secret_key_masked}` : ''}
        </div>
      )}

      <form onSubmit={handleSave} style={{ display: 'grid', gap: '.7rem' }}>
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
          <span className="muted" style={{ fontSize: '.78rem' }}>
            Used for permits, utility bills, citations, and reservations when Stripe Checkout is not enabled. CPTeller URLs are automatically pre-filled.
          </span>
        </div>

        <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', fontSize: '.9rem', cursor: 'pointer' }}>
          <input
            type="checkbox"
            style={{ width: 'auto', flexShrink: 0 }}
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
