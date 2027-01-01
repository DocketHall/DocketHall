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
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { AppForm } from '../../core/form.js';
import { useApi } from '../../core/useApi.js';
import MailVendorFields from './MailVendorFields.jsx';
import { MAIL_API_URLS } from './mailVendors.js';
import ReturnAddressFields from './ReturnAddressFields.jsx';
import SettingsLoadError from './SettingsLoadError.jsx';
import { useBesideForm } from './useBesideForm.js';
import type { PrintMailConfig } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { PrintMailConfigOut } from '../../core/apiTypes/index.js';

const PATH = '/api/integrations/print-mail';

const formOf = (cfg?: PrintMailConfig) => ({
  enabled: Boolean(cfg?.enabled),
  vendor: cfg?.vendor || 'lob',
  api_url: cfg?.api_url || MAIL_API_URLS.lob,
  api_key: '',
  webhook_secret: '',
  from_name: cfg?.from_name || '',
  from_address_line1: cfg?.from_address_line1 || '',
  from_city: cfg?.from_city || '',
  from_state: cfg?.from_state || '',
  from_zip: cfg?.from_zip || '',
  address_placement: cfg?.address_placement || 'insert_blank_page',
  color: Boolean(cfg?.color),
});

export type PrintMailForm = AppForm<ReturnType<typeof formOf>>;

export function PrintMailCard({ showToast }: { showToast: ShowToast }) {
  const { data: cfg, error: loadError, reload, change } = useApi<PrintMailConfigOut>(PATH, { fallback: 'Request failed.' });
  const form = useAppForm({
    values: formOf(cfg),
    blankAfter: true, // the keys are not left on the page
    send: (values) => api<PrintMailConfigOut>(PATH, {
      method: 'PUT',
      body: JSON.stringify({
        ...values,
        api_url: values.api_url.trim(),
        api_key: values.api_key.trim() || undefined,
        webhook_secret: values.webhook_secret.trim() || undefined,
        from_name: values.from_name.trim(),
        from_address_line1: values.from_address_line1.trim(),
        from_city: values.from_city.trim(),
        from_state: values.from_state.trim(),
        from_zip: values.from_zip.trim(),
      }),
    }),
    done: (updated) => {
      change(() => updated);
      showToast('Print & Mail settings saved', 'ok');
    },
  });
  const [working, run] = useBesideForm(form);
  const busy = form.busy || working;

  const removeConfig = () => run(async () => {
    const answer = await api<PrintMailConfigOut>(PATH, { method: 'DELETE' });
    change(() => answer);
    form.startOver();
    showToast('Print & Mail configuration removed', 'ok');
  });

  return (
    <div className="card">
      <div className="between wraps-head">
        <div>
          <h2 className="flush">Automated Print &amp; Mail (Utility Bills)</h2>
          <p className="muted subtitle">
            Automatically send generated water &amp; utility statement PDFs to a print-and-mail vendor (Lob, PostGrid, or custom webhook).
          </p>
        </div>
        <Tag tone={cfg?.enabled ? 'ok' : 'warn'}>
          {cfg?.enabled ? `Enabled (${cfg.vendor})` : 'Not Enabled'}
        </Tag>
      </div>

      <SettingsLoadError message={loadError} onRetry={reload} />

      <Form of={form} className="stack">
        <MailVendorFields form={form} cfg={cfg} />

        <ReturnAddressFields form={form} />

        <div className="cluster-section">
          <label className="check-option">
            <input type="checkbox" {...form.register('enabled')} />
            <span>Enable automated Print &amp; Mail dispatch for utility batches</span>
          </label>
          <label className="check-option">
            <input type="checkbox" {...form.register('color')} />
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
      </Form>
    </div>
  );
}
