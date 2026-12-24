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
import ModalDialog from '../../core/ModalDialog.jsx';
import { ROLE_LABELS } from '../../core/api.js';
import AccessSummary from './AccessSummary.jsx';
import { CUSTOM } from './constants.js';

export default function GrantsDialog({ grants, positions, groupedPerms, typePermissions, permissionsCatalog }) {
  const {
    grantsUser, setGrantsUser, grantsRole, grantsPosition, setGrantsPosition, grantsDraft,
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
      onClose={() => { if (!savingGrants) setGrantsUser(null); }}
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
            <BusyButton type="button" className="btn" busy={savingGrants} onClick={() => setGrantsUser(null)}>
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
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '.5rem', marginBottom: '.65rem', fontSize: '.8rem' }}>
      <span
        className="badge"
        style={{ background: 'var(--cd-slate-100)', color: 'var(--cd-slate-700)', border: '1px solid var(--cd-slate-300)', fontWeight: 500 }}
      >
        Role ({roleLabel}): {roleCount}
      </span>
      <span
        className="badge"
        style={{ background: 'var(--cd-blue-50)', color: 'var(--cd-blue-800)', border: '1px solid var(--cd-blue-200)', fontWeight: 500 }}
      >
        Extra added: {extraCount}
      </span>
      {removedCount > 0 && (
        <span
          className="badge"
          style={{ background: 'var(--cd-red-50)', color: 'var(--cd-red-800)', border: '1px solid var(--cd-red-200)', fontWeight: 500 }}
        >
          Will remove: {removedCount}
        </span>
      )}
    </div>
  );
}

function GrantsPermissions({ groupedPerms, rolePerms, originalPerms, roleLabel, grantsDraft, toggleDraftPerm }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 290px), 1fr))', gap: '.75rem' }}>
      {groupedPerms.map(grp => {
        const activeCount = grp.items.filter(p => rolePerms.has(p.key) || grantsDraft.includes(p.key)).length;
        return (
          <div key={grp.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: '6px', padding: '.65rem .8rem', background: 'var(--cd-slate-50)' }}>
            <div className="between" style={{ gap: '.5rem', marginBottom: '.45rem' }}>
              <div style={{ fontSize: '.78rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-slate-600)' }}>
                {grp.title}
              </div>
              {activeCount > 0 && (
                <span style={{ fontSize: '.72rem', color: 'var(--cd-slate-600)', fontWeight: 600 }}>
                  {activeCount}/{grp.items.length}
                </span>
              )}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.3rem' }}>
              {grp.items.map(p => {
                const included = rolePerms.has(p.key);
                const isExtra = !included && grantsDraft.includes(p.key);
                const checked = included || isExtra;
                const isRemoved = !checked && originalPerms.has(p.key);
                const rowStyle = included
                  ? { background: 'var(--cd-slate-100)', border: '1px solid var(--cd-slate-200)' }
                  : isExtra
                    ? { background: 'var(--cd-blue-50)', border: '1px solid var(--cd-blue-200)' }
                    : isRemoved
                      ? { background: 'var(--cd-red-50)', border: '1px solid var(--cd-red-200)' }
                      : { background: 'transparent', border: '1px solid transparent' };
                return (
                  <div
                    key={p.key}
                    style={{
                      ...rowStyle,
                      borderRadius: '5px',
                      padding: '.25rem .4rem',
                      display: 'flex',
                      alignItems: 'flex-start',
                      justifyContent: 'space-between',
                      gap: '.4rem',
                      lineHeight: 1.35,
                    }}
                  >
                    <label
                      style={{
                        display: 'flex',
                        alignItems: 'flex-start',
                        gap: '.45rem',
                        fontSize: '.86rem',
                        cursor: included ? 'default' : 'pointer',
                        lineHeight: 1.35,
                        color: included ? 'var(--cd-slate-700)' : isExtra ? 'var(--cd-blue-900)' : isRemoved ? 'var(--cd-red-800)' : undefined,
                        textDecoration: isRemoved ? 'line-through' : undefined,
                        flex: 1,
                        minWidth: 0,
                      }}
                      title={included ? `Included in ${roleLabel}` : isRemoved ? 'Will be removed on save' : undefined}
                    >
                      <input
                        type="checkbox"
                        style={{ width: 'auto', margin: '0.18rem 0 0', flexShrink: 0 }}
                        checked={checked}
                        disabled={included}
                        onChange={() => toggleDraftPerm(p.key)}
                      />
                      <span>{p.label}</span>
                    </label>
                    {included && (
                      <span
                        className="badge"
                        style={{ background: 'var(--cd-slate-200)', color: 'var(--cd-slate-700)', fontSize: '.68rem', padding: '.1rem .4rem', flexShrink: 0 }}
                      >
                        Role
                      </span>
                    )}
                    {isExtra && (
                      <span
                        className="badge"
                        style={{ background: 'var(--cd-blue-100)', color: 'var(--cd-blue-800)', fontSize: '.68rem', padding: '.1rem .4rem', flexShrink: 0 }}
                      >
                        Extra
                      </span>
                    )}
                    {isRemoved && (
                      <span
                        className="badge"
                        style={{ background: 'var(--cd-red-100)', color: 'var(--cd-red-800)', fontSize: '.68rem', padding: '.1rem .4rem', flexShrink: 0 }}
                      >
                        Removed
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
