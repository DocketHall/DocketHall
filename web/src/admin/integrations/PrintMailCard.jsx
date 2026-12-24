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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import MailVendorFields from './MailVendorFields.jsx';
import ReturnAddressFields from './ReturnAddressFields.jsx';
import SettingsLoadError from './SettingsLoadError.jsx';
import { usePrintMail } from './usePrintMail.js';

export function PrintMailCard({ showToast }) {
  const mail = usePrintMail(showToast);
  const { cfg, loadError, load, enabled, setEnabled, color, setColor, busy, error, removeConfig, save } = mail;

  return (
    <div className="card u-mt-100">
      <div className="between u-mb-75 u-wrap-wrap u-gap-50">
        <div>
          <h2 className="u-m-0">Automated Print &amp; Mail (Utility Bills)</h2>
          <p className="muted u-m-p25rem-0-0 u-fs-90">
            Automatically send generated water &amp; utility statement PDFs to a print-and-mail vendor (Lob, PostGrid, or custom webhook).
          </p>
        </div>
        <span className={`badge ${cfg?.enabled ? 'ok' : 'draft'}`}>
          {cfg?.enabled ? `Enabled (${cfg.vendor})` : 'Not Enabled'}
        </span>
      </div>

      <SettingsLoadError message={loadError} onRetry={load} />

      <form
        className="u-display-grid u-gap-75"
        onSubmit={save}
      >
        <FormError error={error} fields={{ vendor: 'mail-vendor', api_url: 'mail-api-url', api_key: 'mail-api-key', webhook_secret: 'mail-webhook-secret', from_name: 'mail-from-name', from_address_line1: 'mail-from-line1', from_city: 'mail-from-city', from_state: 'mail-from-state', from_zip: 'mail-from-zip', address_placement: 'mail-address-placement' }} />
        <MailVendorFields mail={mail} />

        <ReturnAddressFields mail={mail} />

        <div className="u-display-flex u-wrap-wrap u-gap-125">
          <label className="u-display-flex u-items-center u-gap-50 u-fs-90 u-cursor-pointer">
            <input type="checkbox" className="u-w-auto" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            <span>Enable automated Print &amp; Mail dispatch for utility batches</span>
          </label>
          <label className="u-display-flex u-items-center u-gap-50 u-fs-90 u-cursor-pointer">
            <input type="checkbox" className="u-w-auto" checked={color} onChange={(e) => setColor(e.target.checked)} />
            <span>Print in color</span>
          </label>
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
            {busy ? 'Saving…' : 'Save Print & Mail Settings'}
          </BusyButton>
          {cfg?.has_api_key && (
            <BusyButton
              type="button"
              className="btn danger"
              busy={busy}
              onClick={removeConfig}
            >
              Remove
            </BusyButton>
          )}
        </div>
      </form>
    </div>
  );
}
