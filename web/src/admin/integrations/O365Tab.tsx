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

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import { api } from '../../core/api.js';
import Tag from '../../core/Tag.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import SectionLoadError from './SectionLoadError.jsx';
import { SETTINGS_FAILED, SETTINGS_PAGE } from './settingsPage.js';
import { useBesideForm } from './useBesideForm.js';
import type { O365Config } from './types.js';
import type { O365ConfigOut } from '../../core/apiTypes/index.js';

const PATH = '/api/integrations/o365';

const formOf = (cfg?: O365Config) => ({
  enabled: Boolean(cfg?.enabled),
  tenant_id: cfg?.tenant_id || '',
  client_id: cfg?.client_id || '',
  client_secret: '',
  allowed_domains: cfg?.allowed_domains || '',
  auto_provision: Boolean(cfg?.auto_provision),
  default_role: cfg?.default_role || 'non_admin_staff',
});

export default function O365Tab() {
  const loaded = useApi<O365ConfigOut>(PATH, SETTINGS_FAILED);
  const cfg = loaded.data;
  const [message, setMessage] = useState('');
  const form = useAppForm({
    values: formOf(cfg),
    blankAfter: true, // the secret is not left on the page
    ...SETTINGS_PAGE,
    send: (values) => {
      setMessage('');
      return api<O365ConfigOut>(PATH, {
        method: 'PUT',
        body: JSON.stringify({
          ...values,
          tenant_id: values.tenant_id.trim(),
          client_id: values.client_id.trim(),
          client_secret: values.client_secret.trim(),
          allowed_domains: values.allowed_domains.trim(),
        }),
      });
    },
    done: (updated) => {
      loaded.change(() => updated);
      setMessage('Microsoft 365 SSO settings saved.');
    },
  });
  const [working, run] = useBesideForm(form);
  const busy = form.busy || working;
  const autoProvision = useWatch({ control: form.control, name: 'auto_provision' });

  const remove = () => run(async () => {
    setMessage('');
    await api(PATH, { method: 'DELETE' });
    await refresh(PATH);
    form.startOver();
    setMessage('Microsoft 365 SSO configuration removed.');
  });

  return (
    <>
      <SectionLoadError message={loaded.error} onRetry={loaded.reload} />
      <div className="card">
        <div className="between gap-below">
          <div>
            <h2 className="flush">Microsoft 365 / Entra ID SSO (Optional)</h2>
            <p className="muted subtitle">
              Allow staff and council members to sign in with their municipal Microsoft 365 account via OpenID Connect.
            </p>
          </div>
          <Tag tone={cfg?.enabled ? 'ok' : 'warn'}>
            {cfg?.enabled ? 'Enabled' : 'Optional / Off'}
          </Tag>
        </div>
        {cfg?.redirect_uri && (
          <div className="surface box-pad gap-below small-text">
            <strong>Azure Redirect URI:</strong> <code>{cfg.redirect_uri}</code>
          </div>
        )}
        <Form of={form} className="single-column column-narrow">
          <label className="check-option">
            <input type="checkbox" {...form.register('enabled')} />
            <span>Enable &ldquo;Sign in with Microsoft&rdquo; on login screen</span>
          </label>
          <div className="field">
            <label htmlFor="o365-tid">Entra Tenant ID</label>
            <input id="o365-tid" placeholder="e.g. 00000000-0000-0000-0000-000000000000" {...form.register('tenant_id')} />
          </div>
          <div className="field">
            <label htmlFor="o365-cid">Application (Client) ID</label>
            <input id="o365-cid" placeholder="e.g. 11111111-1111-1111-1111-111111111111" {...form.register('client_id')} />
          </div>
          <div className="field">
            <label htmlFor="o365-sec">{cfg?.has_client_secret ? 'Replace Client Secret (leave blank to keep current)' : 'Client Secret'}</label>
            <input id="o365-sec" type="password" autoComplete="new-password" {...form.register('client_secret')} />
          </div>
          <div className="field">
            <label htmlFor="o365-dom">Allowed Email Domains (comma-separated; required to create accounts automatically)</label>
            <input id="o365-dom" placeholder="e.g. cityofmillbrook.gov" {...form.register('allowed_domains')} />
          </div>
          <label className="check-option">
            <input type="checkbox" {...form.register('auto_provision')} />
            <span>Auto-provision new accounts for verified domain logins</span>
          </label>
          {autoProvision && (
            <div className="field">
              <label htmlFor="o365-role">Default Role for Auto-Provisioned Users</label>
              <select id="o365-role" {...form.register('default_role')}>
                <option value="non_admin_staff">Non-Administrative Staff</option>
                <option value="admin_staff">Administrative Staff</option>
                <option value="council_member">Council Member</option>
                <option value="read_only">Read-Only</option>
                <option value="applicant">Applicant / Resident</option>
              </select>
            </div>
          )}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>{busy ? 'Saving…' : 'Save Microsoft 365 SSO'}</BusyButton>
            {cfg?.has_client_secret && <BusyButton className="btn danger" busy={busy} onClick={remove}>Remove</BusyButton>}
            <LiveStatus className="ok-msg flush">{message}</LiveStatus>
          </div>
        </Form>
      </div>
    </>
  );
}
