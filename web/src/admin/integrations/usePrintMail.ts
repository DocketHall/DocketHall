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
import type { MailVendor, PrintMailConfig } from './types.js';
import type { PrintMailConfigOut } from '../../core/apiTypes/index.js';

const MAIL_API_URLS: Record<MailVendor, string> = {
  lob: 'https://api.lob.com/v1/letters',
  postgrid: 'https://api.postgrid.com/print-mail/v1/letters',
  custom_webhook: '',
};

// The server compares the same parts of the address before it reuses a saved key.
function mailDestination(vendor: MailVendor, url: string) {
  try {
    const u = new URL(url.trim() || MAIL_API_URLS[vendor]);
    return `${vendor} ${u.origin}`;
  } catch {
    return `${vendor} ${url.trim()}`;
  }
}

const formOf = (cfg?: PrintMailConfig) => ({
  enabled: Boolean(cfg?.enabled),
  vendor: cfg?.vendor || 'lob',
  apiUrl: cfg?.api_url || MAIL_API_URLS.lob,
  apiKey: '',
  webhookSecret: '',
  fromName: cfg?.from_name || '',
  fromLine1: cfg?.from_address_line1 || '',
  fromCity: cfg?.from_city || '',
  fromState: cfg?.from_state || '',
  fromZip: cfg?.from_zip || '',
  placement: cfg?.address_placement || 'insert_blank_page',
  color: Boolean(cfg?.color),
});

/** The saved print-and-mail vendor and the form that changes it. */
export function usePrintMail(showToast: ShowToast) {
  const loaded = useApi<PrintMailConfigOut>('/api/integrations/print-mail', { fallback: 'Request failed.' });
  const cfg = loaded.data;
  const edits = useRecordEdits('print-mail', formOf(cfg));
  const form = edits.values;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const needsNewKey = Boolean(cfg?.has_api_key)
    && mailDestination(form.vendor, form.apiUrl) !== mailDestination(cfg?.vendor || 'lob', cfg?.api_url || '');

  const changeVendor = (vendor: MailVendor) => {
    edits.setValues({ vendor, apiUrl: cfg?.vendor === vendor && cfg.api_url ? cfg.api_url : MAIL_API_URLS[vendor] });
  };

  const showSaved = (answer: PrintMailConfig) => {
    loaded.change(() => answer);
    edits.markSaved(form);
  };

  const removeConfig = async () => {
    setBusy(true);
    setError(null);
    try {
      showSaved(await api<PrintMailConfigOut>('/api/integrations/print-mail', { method: 'DELETE' }));
      showToast('Print & Mail configuration removed', 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const updated = await api<PrintMailConfigOut>('/api/integrations/print-mail', {
        method: 'PUT',
        body: JSON.stringify({
          enabled: form.enabled,
          vendor: form.vendor,
          api_url: form.apiUrl.trim(),
          api_key: form.apiKey.trim() || undefined,
          webhook_secret: form.webhookSecret.trim() || undefined,
          from_name: form.fromName.trim(),
          from_address_line1: form.fromLine1.trim(),
          from_city: form.fromCity.trim(),
          from_state: form.fromState.trim(),
          from_zip: form.fromZip.trim(),
          address_placement: form.placement,
          color: form.color,
        }),
      });
      showSaved(updated);
      showToast('Print & Mail settings saved', 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return {
    cfg, form, type: edits.setValues, changeVendor, busy, error, needsNewKey, loadError: loaded.error, load: loaded.reload, removeConfig, save,
  };
}

export type PrintMail = ReturnType<typeof usePrintMail>;
