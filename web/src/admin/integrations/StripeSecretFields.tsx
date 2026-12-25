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
import type { StripeSettings } from './useStripeSettings.js';

export default function StripeSecretFields({ stripe }: { stripe: StripeSettings }) {
  const { cfg, secretKey, setSecretKey, currency, setCurrency, webhookSecret, setWebhookSecret } = stripe;
  return (
    <>
      <div className="row">
        <div className="field field-main">
          <label htmlFor="stripe-sk">
            {cfg?.has_secret_key ? 'Replace Stripe Secret Key (leave blank to keep current)' : 'Stripe Secret Key (sk_test_... or sk_live_...)'}
          </label>
          <input
            id="stripe-sk"
            type="password"
            autoComplete="new-password"
            placeholder={cfg?.has_secret_key ? 'Enter new secret key to replace…' : 'sk_test_... or sk_live_...'}
            value={secretKey}
            onChange={(e) => setSecretKey(e.target.value)}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="stripe-cur">Currency</label>
          <select id="stripe-cur" value={currency} onChange={(e) => setCurrency(e.target.value)}>
            <option value="usd">USD ($)</option>
            <option value="cad">CAD ($)</option>
          </select>
        </div>
      </div>

      <div className="row">
        <div className="field field-lg">
          <label htmlFor="stripe-wh">
            {cfg?.has_webhook_secret ? 'Replace Webhook Signing Secret (leave blank to keep current)' : 'Webhook Signing Secret (whsec_..., required for online payments)'}
          </label>
          <input
            id="stripe-wh"
            type="password"
            autoComplete="new-password"
            placeholder={cfg?.has_webhook_secret ? 'Saved (enter to replace)' : 'whsec_...'}
            value={webhookSecret}
            onChange={(e) => setWebhookSecret(e.target.value)}
          />
        </div>
        <div className="field field-lg">
          <label htmlFor="stripe-webhook-url">Webhook Endpoint URL (for Stripe Dashboard)</label>
          <input id="stripe-webhook-url" readOnly aria-describedby="stripe-webhook-events" value={`${window.location.origin}/api/payments/webhook`} />
          <small id="stripe-webhook-events" className="muted">
            Events to send: checkout.session.completed, checkout.session.async_payment_succeeded, charge.dispute.created, charge.refunded, refund.failed, refund.updated
          </small>
        </div>
      </div>
    </>
  );
}
