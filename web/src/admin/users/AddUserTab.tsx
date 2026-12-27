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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import AccessSummary from './AccessSummary.jsx';
import { CUSTOM } from './constants.js';
import NewUserPermissions from './NewUserPermissions.jsx';
import NewUserFields from './NewUserFields.jsx';
import type { CatalogPermission, PermissionGroup } from './types.js';
import type { NewUserForm } from './useNewUserForm.js';

interface AddUserTabProps {
  form: NewUserForm;
  groupedPerms: PermissionGroup[];
  permissionsCatalog: CatalogPermission[];
}

export default function AddUserTab({ form, groupedPerms, permissionsCatalog }: AddUserTabProps) {
  const {
    role, setRole, newPerms, positions, typePermissions, position, setPosition,
    customOpen, setCustomOpen, err, choosePosition, toggleNewPerm, creating, handleCreate,
  } = form;
  return (
    <div className="card" data-no-unsaved>
      <h2>Add User</h2>
      <form id="add-user-form" onSubmit={handleCreate} className="row">
        <FormError error={err} fields={{ email: 'new-email', first_name: 'new-first-name', last_name: 'new-last-name', title: 'new-title', role: 'new-role' }} />
          <NewUserFields form={form} />
        {positions.length > 0 && (
          <div className="field">
            <label htmlFor="new-position">Position<RequiredMark /></label>
            <select id="new-position" required value={position} onChange={(e) => choosePosition(e.target.value)}>
              <option value="" disabled>Choose their job…</option>
              {positions.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
              <option value={CUSTOM}>Custom</option>
            </select>
          </div>
        )}
      </form>
      {position && position !== CUSTOM && (
        <AccessSummary role={role} extra={newPerms} typePermissions={typePermissions} catalog={permissionsCatalog} />
      )}
      <details open={customOpen} onToggle={(e) => setCustomOpen(e.currentTarget.open)} className="gap-above">
        <summary>Customize</summary>
        <div className="field gap-above">
          <label htmlFor="new-role">User Type</label>
          <select id="new-role" value={role} onChange={(e) => { setPosition(CUSTOM); setRole(e.target.value); }}>
            <option value="council_member">Council Member</option>
            <option value="admin_staff">Administrative Staff</option>
            <option value="non_admin_staff">Non-Administrative Staff</option>
            <option value="applicant">Applicant / Citizen</option>
            <option value="read_only">Read-Only</option>
          </select>
        </div>
        <NewUserPermissions groupedPerms={groupedPerms} newPerms={newPerms} toggleNewPerm={toggleNewPerm} />
      </details>
      <BusyButton type="submit" form="add-user-form" className="btn primary gap-above" busy={creating}>{creating ? 'Creating…' : 'Create User'}</BusyButton>
    </div>
  );
}
