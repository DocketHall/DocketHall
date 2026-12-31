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
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import AccessSummary from './AccessSummary.jsx';
import { CUSTOM } from './constants.js';
import NewUserPermissions from './NewUserPermissions.jsx';
import NewUserFields from './NewUserFields.jsx';
import type { CatalogPermission, PermissionGroup, Position, TypePermissions } from './types.js';
import type { NewUserForm } from './useNewUserForm.js';

interface AddUserTabProps {
  form: NewUserForm;
  positions: Position[];
  positionsFailed: boolean;
  typePermissions: TypePermissions;
  groupedPerms: PermissionGroup[];
  permissionsCatalog: CatalogPermission[];
}

export default function AddUserTab({ form, positions, positionsFailed, typePermissions, groupedPerms, permissionsCatalog }: AddUserTabProps) {
  const { control } = form;
  const role = useWatch({ control, name: 'role' });
  const permissions = useWatch({ control, name: 'permissions' });
  const position = useWatch({ control, name: 'position' });
  const [customChosen, setCustomOpen] = useState<boolean | null>(null);
  // Without the positions, the fields are filled in by hand.
  const customOpen = customChosen ?? (positionsFailed || position === CUSTOM);

  const choosePosition = (key: string) => {
    const chosen = positions.find(p => p.key === key);
    if (!chosen) {
      setCustomOpen(true);
      return;
    }
    form.set('role', chosen.role);
    form.set('permissions', chosen.permissions);
  };

  const togglePermission = (key: string) => {
    form.set('position', CUSTOM);
    form.set('permissions', permissions.includes(key) ? permissions.filter(p => p !== key) : [...permissions, key]);
  };

  return (
    <div className="card">
      <h2>Add User</h2>
      <Form of={form} id="add-user-form" className="row" fields={{ email: 'new-email', first_name: 'new-first-name', last_name: 'new-last-name', title: 'new-title', role: 'new-role' }}>
        <NewUserFields form={form} />
        {positions.length > 0 && (
          <Field label="Position" required>
            <select id="new-position" {...form.register('position', { onChange: (e) => choosePosition(e.target.value) })}>
              <option value="" disabled>Choose their job…</option>
              {positions.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
              <option value={CUSTOM}>Custom</option>
            </select>
          </Field>
        )}
      </Form>
      {position && position !== CUSTOM && (
        <AccessSummary role={role} extra={permissions} typePermissions={typePermissions} catalog={permissionsCatalog} />
      )}
      <details open={customOpen} onToggle={(e) => setCustomOpen(e.currentTarget.open)} className="gap-above">
        <summary>Customize</summary>
        <div className="field gap-above">
          <label htmlFor="new-role">User Type</label>
          <select id="new-role" {...form.register('role', { onChange: () => form.set('position', CUSTOM) })}>
            <option value="council_member">Council Member</option>
            <option value="admin_staff">Administrative Staff</option>
            <option value="non_admin_staff">Non-Administrative Staff</option>
            <option value="applicant">Applicant / Citizen</option>
            <option value="read_only">Read-Only</option>
          </select>
        </div>
        <NewUserPermissions groupedPerms={groupedPerms} newPerms={permissions} toggleNewPerm={togglePermission} />
      </details>
      <BusyButton type="submit" form="add-user-form" className="btn primary gap-above" busy={form.busy}>{form.busy ? 'Creating…' : 'Create User'}</BusyButton>
    </div>
  );
}
