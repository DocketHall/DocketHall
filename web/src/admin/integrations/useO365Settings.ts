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
import { refresh } from '../../core/loaded.js';
import { useRecordEdits } from '../../core/recordForm.js';
import { useApi } from '../../core/useApi.js';
import { SETTINGS_PAGE, SETTINGS_FAILED } from './settingsPage.js';
import type { O365Config, StatusLine } from './types.js';
import type { O365ConfigOut } from '../../core/apiTypes/index.js';

const formOf = (cfg?: O365Config) => ({
  enabled: Boolean(cfg?.enabled),
  tenantId: cfg?.tenant_id || '',
  clientId: cfg?.client_id || '',
  secret: '',
  domains: cfg?.allowed_domains || '',
  autoProvision: Boolean(cfg?.auto_provision),
  defaultRole: cfg?.default_role || 'non_admin_staff',
});

export function useO365Settings() {
  const loaded = useApi<O365ConfigOut>('/api/integrations/o365', SETTINGS_FAILED);
  const edits = useRecordEdits('o365', formOf(loaded.data), SETTINGS_PAGE);
  const form = edits.values;
  const [o365Busy, setO365Busy] = useState(false);
  const [o365Msg, setO365Msg] = useState<StatusLine>({ text: '', isError: false });
  const [o365Error, setO365Error] = useState<unknown>(null);

  async function removeO365() {
    setO365Busy(true);
    setO365Msg({ text: '', isError: false });
    setO365Error(null);
    try {
      await api('/api/integrations/o365', { method: 'DELETE' });
      await refresh('/api/integrations/o365');
      edits.markSaved(form);
      setO365Msg({ text: 'Microsoft 365 SSO configuration removed.', isError: false });
    } catch (err) {
      setO365Error(err);
    } finally {
      setO365Busy(false);
    }
  }

  async function saveO365(e: React.FormEvent) {
    e.preventDefault();
    setO365Busy(true);
    setO365Msg({ text: '', isError: false });
    setO365Error(null);
    try {
      const updated = await api<O365ConfigOut>('/api/integrations/o365', {
        method: 'PUT',
        body: JSON.stringify({
          enabled: form.enabled,
          tenant_id: form.tenantId.trim(),
          client_id: form.clientId.trim(),
          client_secret: form.secret.trim(),
          allowed_domains: form.domains.trim(),
          auto_provision: form.autoProvision,
          default_role: form.defaultRole,
        }),
      });
      loaded.change(() => updated);
      edits.markSaved(form);
      setO365Msg({ text: 'Microsoft 365 SSO settings saved.', isError: false });
    } catch (err) {
      setO365Error(err);
    } finally {
      setO365Busy(false);
    }
  }

  return {
    o365Cfg: loaded.data, form, type: edits.setValues, o365Busy, o365Msg, o365Error, loadError: loaded.error, reload: loaded.reload,
    removeO365, saveO365,
  };
}

export type O365Settings = ReturnType<typeof useO365Settings>;
