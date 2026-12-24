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

import React, { useId } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { ROLE_LABELS } from '../../core/api.js';
import AccessSummary from './AccessSummary.jsx';
import { CUSTOM } from './constants.js';

export default function GrantsDialog({ grants, positions, groupedPerms, typePermissions, permissionsCatalog }) {
  const {
    grantsUser, closeGrants, grantsRole, grantsPosition, setGrantsPosition, grantsDraft,
    setGrantsDraft, savingGrants, grantsError, chooseGrantsPosition, toggleDraftPerm, handleSaveGrants,
  } = grants;
  const rolePerms = new Set(typePermissions[grantsRole] || []);
  const originalPerms = new Set([
    ...(typePermissions[grantsUser.role] || []),
    ...(Array.isArray(grantsUser.permissions) ? grantsUser.permissions : []),
  ]);
  const roleLabel = ROLE_LABELS[grantsRole] || grantsRole;
  const roleCount = permissionsCatalog.filter(p => rolePerms.has(p.key)).length;
  const extraCount = permissionsCatalog.filter(p => !rolePerms.has(p.key) && grantsDraft.includes(p.key)).length;
  const removedCount = permissionsCatalog.filter(p => originalPerms.has(p.key) && !rolePerms.has(p.key) && !grantsDraft.includes(p.key)).length;
  return (
    <ModalDialog
      ariaLabelledBy="grants-modal-title"
      onClose={closeGrants}
      className="modal-backdrop"
    >
      <div className="modal-card lg">
        <div className="between" style={{ marginBottom: '.4rem' }}>
          <h2 id="grants-modal-title" style={{ margin: 0 }}>
            Module Grants — {grantsUser.username}
          </h2>
          <span className="badge" style={{ background: 'var(--cd-slate-100)', color: 'var(--cd-steel)' }}>
            {ROLE_LABELS[grantsUser.role] || grantsUser.role}
          </span>
        </div>
        <p className="muted" style={{ fontSize: '.86rem', marginTop: 0, marginBottom: '.85rem' }}>
          Permissions included in this user&apos;s role are already checked. Select any additional module permissions to grant beyond the role preset.
        </p>
        <FormError error={grantsError} />
        {positions.length > 0 && (
          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="grants-position">Position</label>
            <select id="grants-position" value={grantsPosition} onChange={(e) => chooseGrantsPosition(e.target.value)}>
              <option value={CUSTOM}>Custom</option>
              {positions.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
            </select>
          </div>
        )}
        {grantsRole !== grantsUser.role && (
          <p role="status" style={{ fontSize: '.86rem' }}>
            Saving changes the user type from {ROLE_LABELS[grantsUser.role] || grantsUser.role} to {roleLabel}.
          </p>
        )}
        <AccessSummary role={grantsRole} extra={grantsDraft} typePermissions={typePermissions} catalog={permissionsCatalog} />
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
          grantsDraft={grantsDraft}
          toggleDraftPerm={toggleDraftPerm}
        />
        <div className="between" style={{ marginTop: '1rem', paddingTop: '.75rem', borderTop: '1px solid var(--cd-slate-200)' }}>
          <BusyButton
            type="button"
            className="btn sm"
            busy={savingGrants || grantsDraft.length === 0}
            onClick={() => { setGrantsPosition(CUSTOM); setGrantsDraft([]); }}
          >
            Clear Extra Grants ({grantsDraft.length})
          </BusyButton>
          <div className="actions">
            <BusyButton type="button" className="btn" busy={savingGrants} onClick={closeGrants}>
              Cancel
            </BusyButton>
            <BusyButton type="button" className="btn primary" busy={savingGrants} onClick={handleSaveGrants}>
              {savingGrants ? 'Saving…' : 'Save Grants'}
            </BusyButton>
          </div>
        </div>
      </div>
    </ModalDialog>
  );
}

function GrantsLegend({ roleLabel, roleCount, extraCount, removedCount }) {
  return (
    <div className="grants-legend">
      <span className="badge neutral">Role ({roleLabel}): {roleCount}</span>
      <span className="badge info">Extra added: {extraCount}</span>
      {removedCount > 0 && <span className="badge danger">Will remove: {removedCount}</span>}
    </div>
  );
}

function GrantsPermissions({ groupedPerms, rolePerms, originalPerms, roleLabel, grantsDraft, toggleDraftPerm }) {
  const id = useId();
  return (
    <div className="grants-grid">
      {groupedPerms.map(grp => {
        const activeCount = grp.items.filter(p => rolePerms.has(p.key) || grantsDraft.includes(p.key)).length;
        return (
          <fieldset key={grp.id} className="grants-group">
            <legend className="grants-group-title">{grp.title}</legend>
            {activeCount > 0 && (
              <span className="grants-group-count">
                <span aria-hidden="true">{activeCount}/{grp.items.length}</span>
                <span className="sr-only">{activeCount} of {grp.items.length} given</span>
              </span>
            )}
            <div className="grants-list">
              {grp.items.map(p => {
                const included = rolePerms.has(p.key);
                const isExtra = !included && grantsDraft.includes(p.key);
                const checked = included || isExtra;
                const isRemoved = !checked && originalPerms.has(p.key);
                const state = included ? 'role' : isExtra ? 'extra' : isRemoved ? 'removed' : '';
                const badge = { role: 'Role', extra: 'Extra', removed: 'Removed' }[state];
                const meaning = { role: `Included in ${roleLabel}`, extra: 'Added beyond the role', removed: 'Will be removed on save' }[state];
                const stateId = `${id}-${p.key}`;
                return (
                  <div key={p.key} className={`grant-row ${state}`}>
                    <label className="grant-label" title={meaning}>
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
                      <span id={stateId} className="badge">{badge}<span className="sr-only">: {meaning}</span></span>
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
