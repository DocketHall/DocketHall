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

/** The tenant, client, domain and auto-provisioning fields of the Microsoft 365 form. */
export default function O365Fields({ o365 }) {
  const {
    o365Cfg, o365TenantId, setO365TenantId, o365ClientId, setO365ClientId, o365Secret, setO365Secret,
    o365Domains, setO365Domains, o365AutoProv, setO365AutoProv, o365DefaultRole, setO365DefaultRole,
  } = o365;
  return (
    <>
      <div className="field">
        <label htmlFor="o365-tid">Entra Tenant ID</label>
        <input id="o365-tid" placeholder="e.g. 00000000-0000-0000-0000-000000000000" value={o365TenantId} onChange={(e) => setO365TenantId(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="o365-cid">Application (Client) ID</label>
        <input id="o365-cid" placeholder="e.g. 11111111-1111-1111-1111-111111111111" value={o365ClientId} onChange={(e) => setO365ClientId(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="o365-sec">{o365Cfg?.has_client_secret ? 'Replace Client Secret (leave blank to keep current)' : 'Client Secret'}</label>
        <input id="o365-sec" type="password" autoComplete="new-password" value={o365Secret} onChange={(e) => setO365Secret(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="o365-dom">Allowed Email Domains (comma-separated; required to create accounts automatically)</label>
        <input id="o365-dom" placeholder="e.g. cityofmillbrook.gov" value={o365Domains} onChange={(e) => setO365Domains(e.target.value)} />
      </div>
      <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', cursor: 'pointer' }}>
        <input type="checkbox" style={{ width: 'auto' }} checked={o365AutoProv} onChange={(e) => setO365AutoProv(e.target.checked)} />
        <span>Auto-provision new accounts for verified domain logins</span>
      </label>
      {o365AutoProv && (
        <div className="field">
          <label htmlFor="o365-role">Default Role for Auto-Provisioned Users</label>
          <select id="o365-role" value={o365DefaultRole} onChange={(e) => setO365DefaultRole(e.target.value)}>
            <option value="non_admin_staff">Non-Administrative Staff</option>
            <option value="admin_staff">Administrative Staff</option>
            <option value="council_member">Council Member</option>
            <option value="read_only">Read-Only</option>
            <option value="applicant">Applicant / Resident</option>
          </select>
        </div>
      )}
    </>
  );
}
