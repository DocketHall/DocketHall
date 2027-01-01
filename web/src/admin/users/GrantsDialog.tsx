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

import React, { useId, useState } from 'react';
import { useWatch } from 'react-hook-form';
import Tag from '../../core/Tag.jsx';
import type { Tone } from '../../core/Tag.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import { ROLE_LABELS as ROLE_NAMES, api } from '../../core/api.js';
import AccessSummary from './AccessSummary.jsx';
import { CUSTOM } from './constants.js';
import type { StaffAccountOut } from '../../core/apiTypes/index.js';
import type { CatalogPermission, DirectoryUser, PermissionGroup, Position, TypePermissions } from './types.js';

const ROLE_LABELS: Partial<Record<string, string>> = ROLE_NAMES;

// What a ticked or unticked box says about where the permission comes from.
const BADGES: Partial<Record<string, string>> = { role: 'Role', extra: 'Extra', removed: 'Removed' };
const TONES: Partial<Record<string, string>> = { role: 'surface', extra: 'box-info', removed: 'box-error' };
const BADGE_TONES: Partial<Record<string, Tone>> = { role: 'neutral', extra: 'info', removed: 'danger' };

interface GrantsDialogProps {
  account: DirectoryUser;
  onClose: () => void;
  positions: Position[];
  groupedPerms: PermissionGroup[];
  typePermissions: TypePermissions;
  permissionsCatalog: CatalogPermission[];
}

const samePermissions = (a: string[], b: string[]) => a.length === b.length && a.every((key) => b.includes(key));

interface GrantsLegendProps {
  roleLabel: string;
  roleCount: number;
  extraCount: number;
  removedCount: number;
}

interface GrantsPermissionsProps {
  groupedPerms: PermissionGroup[];
  rolePerms: Set<string>;
  originalPerms: Set<string>;
  roleLabel: string;
  grantsDraft: string[];
  toggleDraftPerm: (key: string) => void;
}

export default function GrantsDialog({ account, onClose, positions, groupedPerms, typePermissions, permissionsCatalog }: GrantsDialogProps) {
  const showToast = useToast();
  const [position, setPosition] = useState(CUSTOM);
  const saved = account.permissions || [];
  const form = useAppForm({
    values: { role: account.role, permissions: saved },
    send: ({ role, permissions }) => api<StaffAccountOut>(`/api/users/${account.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ permissions, ...(role !== account.role ? { role } : {}) }),
    }),
    done: async () => {
      onClose();
      await refresh('/api/users');
      showToast('Access updated.', 'ok');
    },
  });
  const role = useWatch({ control: form.control, name: 'role' });
  const permissions = useWatch({ control: form.control, name: 'permissions' });
  // The same boxes ticked in another order are no change.
  const setPermissions = (next: string[]) => form.set('permissions', samePermissions(next, saved) ? saved : next);

  const choosePosition = async (key: string) => {
    const chosen = positions.find(p => p.key === key);
    // Boxes ticked by hand would be replaced without a word.
    if (position === CUSTOM && Object.keys(form.changes()).length > 0 && !(await confirmAction({
      title: 'Replace the permissions you chose?',
      message: `You have changed permissions for ${account.username} by hand. Choosing ${chosen?.label || 'this position'} replaces them with the ones that position comes with. Nothing is saved until you choose Save Grants.`,
      confirmLabel: 'Replace Permissions',
      cancelLabel: 'Keep My Changes',
      danger: true,
    }))) return;
    setPosition(key);
    form.set('role', chosen ? chosen.role : account.role);
    setPermissions(chosen ? chosen.permissions : saved);
  };

  const togglePermission = (key: string) => {
    setPosition(CUSTOM);
    setPermissions(permissions.includes(key) ? permissions.filter(p => p !== key) : [...permissions, key]);
  };

  const rolePerms = new Set(typePermissions[role] || []);
  const originalPerms = new Set([
    ...(typePermissions[account.role] || []),
    ...saved,
  ]);
  const roleLabel = ROLE_LABELS[role] || role;
  const roleCount = permissionsCatalog.filter(p => rolePerms.has(p.key)).length;
  const extraCount = permissionsCatalog.filter(p => !rolePerms.has(p.key) && permissions.includes(p.key)).length;
  const removedCount = permissionsCatalog.filter(p => originalPerms.has(p.key) && !rolePerms.has(p.key) && !permissions.includes(p.key)).length;
  return (
    <ModalDialog
      ariaLabelledBy="grants-modal-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <Form of={form} className="modal-card lg">
        <div className="between gap-below">
          <h2 id="grants-modal-title" className="flush">
            Module Grants — {account.username}
          </h2>
          <Tag>
            {ROLE_LABELS[account.role] || account.role}
          </Tag>
        </div>
        <p className="muted small-text gap-below flush-top">
          Permissions included in this user&apos;s role are already checked. Select any additional module permissions to grant beyond the role preset.
        </p>
        {positions.length > 0 && (
          <div className="field gap-below">
            <label htmlFor="grants-position">Position</label>
            <select id="grants-position" value={position} onChange={(e) => choosePosition(e.target.value)}>
              <option value={CUSTOM}>Custom</option>
              {positions.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
            </select>
          </div>
        )}
        {role !== account.role && (
          <p role="status" className="small-text">
            Saving changes the user type from {ROLE_LABELS[account.role] || account.role} to {roleLabel}.
          </p>
        )}
        <AccessSummary role={role} extra={permissions} typePermissions={typePermissions} catalog={permissionsCatalog} />
        <GrantsLegend
          roleLabel={roleLabel}
          roleCount={roleCount}
          extraCount={extraCount}
          removedCount={removedCount}
        />
        <GrantsPermissions
          groupedPerms={groupedPerms}
          rolePerms={rolePerms}
          originalPerms={originalPerms}
          roleLabel={roleLabel}
          grantsDraft={permissions}
          toggleDraftPerm={togglePermission}
        />
        <div className="between divided">
          <BusyButton
            type="button"
            className="btn sm"
            busy={form.busy || permissions.length === 0}
            onClick={() => { setPosition(CUSTOM); setPermissions([]); }}
          >
            Clear Extra Grants ({permissions.length})
          </BusyButton>
          <div className="actions">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Saving…' : 'Save Grants'}
            </BusyButton>
          </div>
        </div>
      </Form>
    </ModalDialog>
  );
}

function GrantsLegend({ roleLabel, roleCount, extraCount, removedCount }: GrantsLegendProps) {
  return (
    <div className="cluster-center gap-below">
      <Tag>Role ({roleLabel}): {roleCount}</Tag>
      <Tag tone="info">Extra added: {extraCount}</Tag>
      {removedCount > 0 && <Tag tone="danger">Will remove: {removedCount}</Tag>}
    </div>
  );
}

function GrantsPermissions({ groupedPerms, rolePerms, originalPerms, roleLabel, grantsDraft, toggleDraftPerm }: GrantsPermissionsProps) {
  const id = useId();
  return (
    <div className="card-grid">
      {groupedPerms.map(grp => {
        const activeCount = grp.items.filter(p => rolePerms.has(p.key) || grantsDraft.includes(p.key)).length;
        return (
          <fieldset key={grp.id} className="surface box-pad shrinkable flush">
            <legend className="kicker">{grp.title}</legend>
            {activeCount > 0 && (
              <span className="hint-label muted gap-below-sm">
                <span aria-hidden="true">{activeCount}/{grp.items.length}</span>
                <span className="sr-only">{activeCount} of {grp.items.length} given</span>
              </span>
            )}
            <div className="stack-sm">
              {grp.items.map(p => {
                const included = rolePerms.has(p.key);
                const isExtra = !included && grantsDraft.includes(p.key);
                const checked = included || isExtra;
                const isRemoved = !checked && originalPerms.has(p.key);
                const state = included ? 'role' : isExtra ? 'extra' : isRemoved ? 'removed' : '';
                const badge = BADGES[state];
                const tone = TONES[state] || '';
                const meanings: Partial<Record<string, string>> = { role: `Included in ${roleLabel}`, extra: 'Added beyond the role', removed: 'Will be removed on save' };
                const meaning = meanings[state];
                const stateId = `${id}-${p.key}`;
                return (
                  <div key={p.key} className={`between gap-sm box-pad-sm ${tone}`}>
                    <label className="check-option align-top grow" title={meaning}>
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={included}
                        aria-describedby={badge ? stateId : undefined}
                        onChange={() => toggleDraftPerm(p.key)}
                      />
                      <span>{p.label}</span>
                    </label>
                    {badge && (
                      <Tag id={stateId} tone={BADGE_TONES[state]}>{badge}<span className="sr-only">: {meaning}</span></Tag>
                    )}
                  </div>
                );
              })}
            </div>
          </fieldset>
        );
      })}
    </div>
  );
}
