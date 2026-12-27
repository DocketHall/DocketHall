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

import { useCallback, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { fieldMessage } from './fieldMessage.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { GoogleConfig, StatusLine } from './types.js';

export function useGoogleSettings(showToast: ShowToast) {
  const [cfg, setCfg] = useState<GoogleConfig | null>(null);
  const [apiKey, setApiKey] = useState('');
  const [projectId, setProjectId] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
  const [googleError, setGoogleError] = useState<unknown>(null);
  const [statusMsg, setStatusMsg] = useState<StatusLine>({ text: '', isError: false });

  const applyGoogle = useCallback((google: GoogleConfig) => {
    setCfg(google);
    setProjectId(google.project_id || '');
    setEnabled(google.has_api_key ? Boolean(google.enabled) : true);
  }, []);

  // Boolean(cfg) is checked first, so the casts hold.
  useUnsavedChanges(Boolean(cfg) && Boolean(
    Boolean(apiKey.trim())
    || projectId.trim() !== ((cfg as GoogleConfig).project_id || '')
    || ((cfg as GoogleConfig).has_api_key && enabled !== Boolean((cfg as GoogleConfig).enabled))
  ), { within: '/app/integrations' });

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setStatusMsg({ text: '', isError: false });
    setGoogleError(null);
    if (!cfg?.has_api_key && !apiKey.trim()) {
      setGoogleError(fieldMessage('Please enter a Google Cloud API key to link.', 'api_key'));
      return;
    }
    setBusy(true);
    try {
      const payload: Record<string, string | boolean> = {
        project_id: projectId.trim(),
        enabled,
        validate_key: true,
      };
      if (apiKey.trim()) {
        payload.api_key = apiKey.trim();
      }
      const updated = await api<GoogleConfig>('/api/integrations/google-cloud', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setCfg(updated);
      setApiKey('');
      setStatusMsg({
        text: updated.last_status || 'Google Cloud configuration saved.',
        isError: false,
      });
      showToast('Google Cloud settings saved', 'ok');
    } catch (err) {
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleTest() {
    setStatusMsg({ text: 'Validating API key with Google Cloud…', isError: false });
    setGoogleError(null);
    setBusy(true);
    try {
      const res = await api<{ config: GoogleConfig; valid: boolean; message: string }>('/api/integrations/google-cloud/validate', {
        method: 'POST',
        body: JSON.stringify({ api_key: apiKey.trim() || null }),
      });
      if (res.config) setCfg(res.config);
      setStatusMsg({ text: res.valid ? res.message : '', isError: false });
      if (!res.valid) setGoogleError(fieldMessage(res.message, 'api_key'));
      showToast(res.valid ? 'Google Cloud API key is valid' : 'Google Cloud API key validation failed', res.valid ? 'ok' : 'error');
    } catch (err) {
      setStatusMsg({ text: '', isError: false });
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnect() {
    if (!(await confirmAction({ title: 'Remove the stored Google Cloud API key and disable this integration?', message: 'What uses it stops working. To use it again, enter the key again.', confirmLabel: 'Remove', danger: true }))) return;
    setBusy(true);
    setStatusMsg({ text: '', isError: false });
    setGoogleError(null);
    try {
      const updated = await api<GoogleConfig>('/api/integrations/google-cloud', { method: 'DELETE' });
      setCfg(updated);
      setApiKey('');
      setProjectId('');
      setEnabled(true);
      setStatusMsg({ text: 'Google Cloud account unlinked.', isError: false });
      showToast('Google Cloud API key removed', 'ok');
    } catch (err) {
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  return {
    cfg, apiKey, setApiKey, projectId, setProjectId, enabled, setEnabled, busy, googleError, statusMsg,
    applyGoogle, handleSave, handleTest, handleDisconnect,
  };
}

export type GoogleSettings = ReturnType<typeof useGoogleSettings>;
