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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { MailVendor, PrintMailConfig } from './types.js';

const MAIL_API_URLS: Record<MailVendor, string> = {
  lob: 'https://api.lob.com/v1/letters',
  postgrid: 'https://api.postgrid.com/print-mail/v1/letters',
  mailmanapi: 'https://mailmanapi.com/v1/mail',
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

/** The saved print-and-mail vendor and the form that changes it. */
export function usePrintMail(showToast: ShowToast) {
  const [cfg, setCfg] = useState<PrintMailConfig | null>(null);
  const [loadError, setLoadError] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [vendor, setVendor] = useState<MailVendor>('lob');
  const [apiUrl, setApiUrl] = useState('https://api.lob.com/v1/letters');
  const [apiKey, setApiKey] = useState('');
  const [fromName, setFromName] = useState('');
  const [fromLine1, setFromLine1] = useState('');
  const [fromCity, setFromCity] = useState('');
  const [fromState, setFromState] = useState('');
  const [fromZip, setFromZip] = useState('');
  const [placement, setPlacement] = useState('insert_blank_page');
  const [color, setColor] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const showConfig = useCallback((d: PrintMailConfig) => {
    setCfg(d);
    setEnabled(Boolean(d.enabled));
    setVendor(d.vendor || 'lob');
    setApiUrl(d.api_url || MAIL_API_URLS.lob);
    setFromName(d.from_name || '');
    setFromLine1(d.from_address_line1 || '');
    setFromCity(d.from_city || '');
    setFromState(d.from_state || '');
    setFromZip(d.from_zip || '');
    setPlacement(d.address_placement || 'insert_blank_page');
    setColor(Boolean(d.color));
    setApiKey('');
    setWebhookSecret('');
  }, []);

  const load = useCallback(() => {
    setLoadError('');
    api<PrintMailConfig>('/api/integrations/print-mail')
      .then(showConfig)
      .catch((err) => setLoadError(err.message || 'Request failed.'));
  }, [showConfig]);

  useEffect(() => { load(); }, [load]);

  // has_api_key is checked first, so the casts hold.
  const needsNewKey = Boolean(cfg?.has_api_key)
    && mailDestination(vendor, apiUrl) !== mailDestination((cfg as PrintMailConfig).vendor || 'lob', (cfg as PrintMailConfig).api_url || '');

  const changeVendor = (next: MailVendor) => {
    setVendor(next);
    setApiUrl(cfg?.vendor === next && cfg.api_url ? cfg.api_url : MAIL_API_URLS[next]);
  };

  const removeConfig = async () => {
    if (!(await confirmAction({
      title: 'Remove Print & Mail?',
      message: 'This deletes the saved API key and return address, and utility statements stop being mailed automatically.',
      confirmLabel: 'Remove',
      danger: true,
    }))) return;
    setBusy(true);
    setError(null);
    try {
      showConfig(await api<PrintMailConfig>('/api/integrations/print-mail', { method: 'DELETE' }));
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
      const updated = await api<PrintMailConfig>('/api/integrations/print-mail', {
        method: 'PUT',
        body: JSON.stringify({
          enabled,
          vendor,
          api_url: apiUrl.trim(),
          api_key: apiKey.trim() || undefined,
          webhook_secret: webhookSecret.trim() || undefined,
          from_name: fromName.trim(),
          from_address_line1: fromLine1.trim(),
          from_city: fromCity.trim(),
          from_state: fromState.trim(),
          from_zip: fromZip.trim(),
          address_placement: placement,
          color,
        }),
      });
      showConfig(updated);
      showToast('Print & Mail settings saved', 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return {
    cfg, loadError, load, webhookSecret, setWebhookSecret, enabled, setEnabled, vendor, changeVendor,
    apiUrl, setApiUrl, apiKey, setApiKey, fromName, setFromName, fromLine1, setFromLine1, fromCity,
    setFromCity, fromState, setFromState, fromZip, setFromZip, placement, setPlacement, color, setColor,
    busy, error, needsNewKey, removeConfig, save,
  };
}

export type PrintMail = ReturnType<typeof usePrintMail>;
