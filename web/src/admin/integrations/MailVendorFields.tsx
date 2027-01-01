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
import { useWatch } from 'react-hook-form';
import LiveStatus from '../../core/LiveStatus.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { MAIL_API_URLS, mailDestination } from './mailVendors.js';
import type { PrintMailForm } from './PrintMailCard.jsx';
import type { MailVendor, PrintMailConfig } from './types.js';

/** Where statements are sent, and the credentials for it. */
export default function MailVendorFields({ form, cfg }: { form: PrintMailForm; cfg?: PrintMailConfig }) {
  const [vendor, url] = useWatch({ control: form.control, name: ['vendor', 'api_url'] });
  const needsNewKey = Boolean(cfg?.has_api_key)
    && mailDestination(vendor, url) !== mailDestination(cfg?.vendor || 'lob', cfg?.api_url || '');

  const takeAddressOf = (next: MailVendor) => {
    form.set('api_url', cfg?.vendor === next && cfg.api_url ? cfg.api_url : MAIL_API_URLS[next]);
  };

  return (
    <>
      <div className="row">
        <div className="field field-sm">
          <label htmlFor="mail-vendor">Mail Vendor</label>
          <select id="mail-vendor" {...form.register('vendor', { onChange: (e) => takeAddressOf(e.target.value) })}>
            <option value="lob">Lob Letters API</option>
            <option value="postgrid">PostGrid Letters API</option>
            <option value="custom_webhook">Custom Print-Mail Webhook</option>
          </select>
        </div>
        <div className="field field-main">
          <label htmlFor="mail-api-url">API Endpoint URL</label>
          <input id="mail-api-url" type="url" {...form.register('api_url')} />
        </div>
      </div>

      <div className="row">
        <div className="field field-lg">
          <label htmlFor="mail-api-key">API Key {cfg?.has_api_key ? `(saved: ${cfg.api_key_masked})` : ''}{needsNewKey && <RequiredMark />}</label>
          <input
            id="mail-api-key"
            type="password"
            autoComplete="new-password"
            required={needsNewKey}
            aria-describedby={needsNewKey ? 'mail-api-key-note' : undefined}
            placeholder={cfg?.has_api_key && !needsNewKey ? 'Leave blank to keep existing key' : 'live_... or test_...'}
            {...form.register('api_key')}
          />
          <LiveStatus id="mail-api-key-note" className="subtitle">
            {needsNewKey && 'You changed the vendor or the API address. Enter the API key again so the saved one is not sent to a different company.'}
          </LiveStatus>
        </div>
        <div className="field field-md">
          <label htmlFor="mail-address-placement">Address Placement</label>
          <select id="mail-address-placement" {...form.register('address_placement')}>
            <option value="insert_blank_page">Insert Blank Address Page (recommended)</option>
            <option value="top_first_page">Top of First Page</option>
          </select>
        </div>
        <div className="field field-lg">
          <label htmlFor="mail-webhook-url">Delivery Webhook URL</label>
          <input id="mail-webhook-url" readOnly value={`${window.location.origin}/api/utilities/mail-webhook`} />
        </div>
        <div className="field field-lg">
          <label htmlFor="mail-webhook-secret">
            Delivery Webhook Secret {cfg?.has_webhook_secret ? '(saved)' : '(needed for delivery updates)'}
          </label>
          <input
            id="mail-webhook-secret"
            type="password"
            autoComplete="new-password"
            placeholder={cfg?.has_webhook_secret ? 'Leave blank to keep existing secret' : 'From your mail vendor dashboard'}
            {...form.register('webhook_secret')}
          />
        </div>
      </div>
    </>
  );
}
