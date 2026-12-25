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
import type { SettingsSection } from './useSettingsLoader.js';
import type { O365Config, StatusLine } from './types.js';

export function useO365Settings() {
  const [o365Cfg, setO365Cfg] = useState<O365Config | null>(null);
  const [o365Enabled, setO365Enabled] = useState(false);
  const [o365TenantId, setO365TenantId] = useState('');
  const [o365ClientId, setO365ClientId] = useState('');
  const [o365Secret, setO365Secret] = useState('');
  const [o365Domains, setO365Domains] = useState('');
  const [o365AutoProv, setO365AutoProv] = useState(false);
  const [o365DefaultRole, setO365DefaultRole] = useState('non_admin_staff');
  const [o365Busy, setO365Busy] = useState(false);
  const [o365Msg, setO365Msg] = useState<StatusLine>({ text: '', isError: false });
  const [o365Error, setO365Error] = useState<unknown>(null);

  const applyO365 = useCallback((o365: O365Config) => {
    setO365Cfg(o365);
    setO365Enabled(Boolean(o365.enabled));
    setO365TenantId(o365.tenant_id || '');
    setO365ClientId(o365.client_id || '');
    setO365Domains(o365.allowed_domains || '');
    setO365AutoProv(Boolean(o365.auto_provision));
    setO365DefaultRole(o365.default_role || 'non_admin_staff');
  }, []);

  // Boolean(o365Cfg) is checked first, so the casts hold.
  useUnsavedChanges(Boolean(o365Cfg) && (
    o365Enabled !== Boolean((o365Cfg as O365Config).enabled)
    || o365TenantId.trim() !== ((o365Cfg as O365Config).tenant_id || '')
    || o365ClientId.trim() !== ((o365Cfg as O365Config).client_id || '')
    || Boolean(o365Secret.trim())
    || o365Domains.trim() !== ((o365Cfg as O365Config).allowed_domains || '')
    || o365AutoProv !== Boolean((o365Cfg as O365Config).auto_provision)
    || o365DefaultRole !== ((o365Cfg as O365Config).default_role || 'non_admin_staff')
  ), { within: '/app/integrations' });

  async function removeO365(reload: (only: SettingsSection[]) => Promise<void>) {
    if (!(await confirmAction({
      title: 'Remove Microsoft 365 sign-in?',
      message: 'Staff will no longer be able to sign in with Microsoft. Anyone without a DocketHall password needs a password reset to get in.',
      confirmLabel: 'Remove',
      danger: true,
    }))) return;
    setO365Busy(true);
    setO365Msg({ text: '', isError: false });
    setO365Error(null);
    try {
      await api('/api/integrations/o365', { method: 'DELETE' });
      setO365Secret('');
      await reload(['o365']);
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
      const updated = await api<O365Config>('/api/integrations/o365', {
        method: 'PUT',
        body: JSON.stringify({
          enabled: o365Enabled,
          tenant_id: o365TenantId.trim(),
          client_id: o365ClientId.trim(),
          client_secret: o365Secret.trim(),
          allowed_domains: o365Domains.trim(),
          auto_provision: o365AutoProv,
          default_role: o365DefaultRole,
        }),
      });
      setO365Cfg(updated);
      setO365Secret('');
      setO365Msg({ text: 'Microsoft 365 SSO settings saved.', isError: false });
    } catch (err) {
      setO365Error(err);
    } finally {
      setO365Busy(false);
    }
  }

  return {
    o365Cfg, o365Enabled, setO365Enabled, o365TenantId, setO365TenantId, o365ClientId, setO365ClientId,
    o365Secret, setO365Secret, o365Domains, setO365Domains, o365AutoProv, setO365AutoProv,
    o365DefaultRole, setO365DefaultRole, o365Busy, o365Msg, o365Error, applyO365, removeO365, saveO365,
  };
}

export type O365Settings = ReturnType<typeof useO365Settings>;
