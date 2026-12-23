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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';

const MAIL_API_URLS = {
  lob: 'https://api.lob.com/v1/letters',
  postgrid: 'https://api.postgrid.com/print-mail/v1/letters',
  custom_webhook: '',
};

// The server compares the same parts of the address before it reuses a saved key.
function mailDestination(vendor, url) {
  try {
    const u = new URL(url.trim() || MAIL_API_URLS[vendor]);
    return `${vendor} ${u.origin}`;
  } catch {
    return `${vendor} ${url.trim()}`;
  }
}

/** The saved print-and-mail vendor and the form that changes it. */
export function usePrintMail(showToast) {
  const [cfg, setCfg] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [vendor, setVendor] = useState('lob');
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
  const [error, setError] = useState(null);

  const showConfig = useCallback((d) => {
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
    api('/api/integrations/print-mail')
      .then(showConfig)
      .catch((err) => setLoadError(err.message || 'Request failed.'));
  }, [showConfig]);

  useEffect(() => { load(); }, [load]);

  const needsNewKey = Boolean(cfg?.has_api_key)
    && mailDestination(vendor, apiUrl) !== mailDestination(cfg.vendor || 'lob', cfg.api_url || '');

  const changeVendor = (next) => {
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
      showConfig(await api('/api/integrations/print-mail', { method: 'DELETE' }));
      showToast('Print & Mail configuration removed', 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const updated = await api('/api/integrations/print-mail', {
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
