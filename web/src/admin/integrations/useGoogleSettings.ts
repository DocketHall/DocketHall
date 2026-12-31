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
import { fieldMessage } from './fieldMessage.js';
import { SETTINGS_PAGE, SETTINGS_FAILED } from './settingsPage.js';
import type { GoogleConfig, StatusLine } from './types.js';
import type { GoogleConfigOut, GoogleKeyCheckedOut } from '../../core/apiTypes/index.js';

const formOf = (cfg?: GoogleConfig) => ({
  apiKey: '',
  projectId: cfg?.project_id || '',
  enabled: cfg?.has_api_key ? Boolean(cfg.enabled) : true,
});

export function useGoogleSettings(showToast: ShowToast) {
  const loaded = useApi<GoogleConfigOut>('/api/integrations/google-cloud', SETTINGS_FAILED);
  const cfg = loaded.data;
  const edits = useRecordEdits('google', formOf(cfg), SETTINGS_PAGE);
  const form = edits.values;
  const [busy, setBusy] = useState(false);
  const [googleError, setGoogleError] = useState<unknown>(null);
  const [statusMsg, setStatusMsg] = useState<StatusLine>({ text: '', isError: false });

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setStatusMsg({ text: '', isError: false });
    setGoogleError(null);
    if (!cfg?.has_api_key && !form.apiKey.trim()) {
      setGoogleError(fieldMessage('Please enter a Google Cloud API key to link.', 'api_key'));
      return;
    }
    setBusy(true);
    try {
      const payload: Record<string, string | boolean> = {
        project_id: form.projectId.trim(),
        enabled: form.enabled,
        validate_key: true,
      };
      if (form.apiKey.trim()) {
        payload.api_key = form.apiKey.trim();
      }
      const updated = await api<GoogleConfigOut>('/api/integrations/google-cloud', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      loaded.change(() => updated);
      edits.markSaved(form);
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
      const res = await api<GoogleKeyCheckedOut>('/api/integrations/google-cloud/validate', {
        method: 'POST',
        body: JSON.stringify({ api_key: form.apiKey.trim() || null }),
      });
      const { config } = res;
      if (config) loaded.change(() => config);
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
    setBusy(true);
    setStatusMsg({ text: '', isError: false });
    setGoogleError(null);
    try {
      const updated = await api<GoogleConfigOut>('/api/integrations/google-cloud', { method: 'DELETE' });
      loaded.change(() => updated);
      edits.markSaved(form);
      setStatusMsg({ text: 'Google Cloud account unlinked.', isError: false });
      showToast('Google Cloud API key removed', 'ok');
    } catch (err) {
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  return {
    cfg, form, type: edits.setValues, busy, googleError, statusMsg, loadError: loaded.error, reload: loaded.reload,
    handleSave, handleTest, handleDisconnect,
  };
}

export type GoogleSettings = ReturnType<typeof useGoogleSettings>;
