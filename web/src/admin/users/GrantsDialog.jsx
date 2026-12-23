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
          Select any additional module permissions to grant beyond this user&apos;s default role preset.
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
            Saving changes the user type from {ROLE_LABELS[grantsUser.role] || grantsUser.role} to {ROLE_LABELS[grantsRole] || grantsRole}.
          </p>
        )}
        <AccessSummary role={grantsRole} extra={grantsDraft} typePermissions={typePermissions} catalog={permissionsCatalog} />
            <GrantsPermissions groupedPerms={groupedPerms} grantsDraft={grantsDraft} toggleDraftPerm={toggleDraftPerm} />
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

function GrantsPermissions({ groupedPerms, grantsDraft, toggleDraftPerm }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 290px), 1fr))', gap: '.75rem' }}>
      {groupedPerms.map(grp => (
        <div key={grp.id} style={{ border: '1px solid var(--cd-slate-200)', borderRadius: '6px', padding: '.65rem .8rem', background: 'var(--cd-slate-50)' }}>
          <div style={{ fontSize: '.78rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-slate-600)', marginBottom: '.45rem' }}>
            {grp.title}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem' }}>
            {grp.items.map(p => (
              <label key={p.key} style={{ display: 'flex', alignItems: 'flex-start', gap: '.45rem', fontSize: '.86rem', cursor: 'pointer', lineHeight: 1.35 }}>
                <input
                  type="checkbox"
                  style={{ width: 'auto', margin: '0.18rem 0 0', flexShrink: 0 }}
                  checked={grantsDraft.includes(p.key)}
                  onChange={() => toggleDraftPerm(p.key)}
                />
                <span>{p.label}</span>
              </label>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
