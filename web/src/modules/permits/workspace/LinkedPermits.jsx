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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import StatusBadge, { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';

const DIRECTIONS = { prerequisite: 'Prerequisite (Must Approve First)', enables: 'Enables Follow-Up Permit' };

function LinkedPermit({ lp, permit, busy, setBusy, onUpdated, showToast }) {
  const dirLabel = DIRECTIONS[lp.direction] || 'Related Project Permit';
  return (
    <div
      key={lp.link_id}
      className="u-display-flex u-justify-content-space-between u-align-items-center u-gap-0p5rem u-padding-0p45rem-0p65rem u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-6px u-font-size-0p86rem"
    >
      <div>
        <span className="badge neutral u-margin-right-0p4rem">{dirLabel}</span>
        <strong>{lp.permit_number}</strong> — {lp.permit_type_name} ({lp.permit_use_name}){' '}
        <StatusBadge status={lp.status} />
        {lp.project_name && <span className="muted"> · {lp.project_name}</span>}
      </div>
      <BusyButton
        type="button"
        className="btn sm danger"
        busy={busy}
        aria-label={`Unlink permit ${lp.permit_number}`}
        onClick={async () => {
          if (!(await confirmAction({ message: `Remove the link to ${lp.permit_number}?`, confirmLabel: 'Unlink', danger: true }))) return;
          setBusy(true);
          try {
            const updated = await api(`/api/permits/${permit.id}/links/${lp.link_id}`, { method: 'DELETE' });
            onUpdated?.(updated);
            showToast('Link removed', 'ok');
          } catch (err) {
            showToast(err.message, 'error');
          } finally {
            setBusy(false);
          }
        }}
      >
        Unlink
      </BusyButton>
    </div>
  );
}

function LinkForm({
  permit, linkCandidates, linkError, setLinkError, linkTargetId, setLinkTargetId, linkRel, setLinkRel, busy, setBusy, onUpdated, showToast,
}) {
  return (
    <form
      className="row u-align-items-flex-end u-gap-0p5rem"
      onSubmit={async (e) => {
        e.preventDefault();
        setLinkError(null);
        if (!linkTargetId) return;
        setBusy(true);
        try {
          const updated = await api(`/api/permits/${permit.id}/links`, {
            method: 'POST',
            body: JSON.stringify({
              related_permit_id: Number(linkTargetId),
              relationship: linkRel,
            }),
          });
          setLinkTargetId('');
          onUpdated?.(updated);
          showToast('Permits linked', 'ok');
        } catch (err) {
          setLinkError(err);
        } finally {
          setBusy(false);
        }
      }}
    >
      <FormError error={linkError} />
      <div className="field u-flex-1-1-340px u-min-width-0">
        <label htmlFor="permitdetailworkspace-relationship">Relationship</label>
        <select id="permitdetailworkspace-relationship" name="relationship" value={linkRel} onChange={(e) => setLinkRel(e.target.value)}>
          <option value="enabled_by">Requires Prerequisite Permit (e.g. Variance)</option>
          <option value="enables">Enables Follow-Up Permit (e.g. Building Permit)</option>
          <option value="related">Related Project Permit</option>
        </select>
      </div>
      <div className="field u-flex-1-1-260px u-min-width-0">
        <label htmlFor="permitdetailworkspace-select-permit">Select Permit</label>
        <select id="permitdetailworkspace-select-permit" name="related_permit_id" value={linkTargetId} onChange={(e) => setLinkTargetId(e.target.value)}>
          <option value="">Choose a permit...</option>
          {linkCandidates.map((c) => (
            <option key={c.id} value={String(c.id)}>
              {c.permit_number} — {c.permit_type_name} ({formatStatusLabel(c.status)}){c.property_address ? ` @ ${c.property_address}` : ''}
            </option>
          ))}
        </select>
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={busy || !linkTargetId}>
        + Link Permit
      </BusyButton>
    </form>
  );
}

export default function LinkedPermits(props) {
  const { permit, busy, setBusy, onUpdated, showToast } = props;
  return (
    <details open={(permit.linked_permits || []).length > 0} className="u-margin-top-1p25rem u-border-top-1px-solid-slate-200 u-padding-top-1rem">
      <summary className="u-cursor-pointer u-font-weight-700 u-font-size-1rem u-margin-bottom-0p5rem">
        Linked &amp; Prerequisite Permits ({(permit.linked_permits || []).length})
      </summary>
      {(permit.linked_permits || []).length === 0 ? (
        <p className="muted u-margin-0-0-0p65rem u-font-size-0p88rem">
          No linked permits yet. Link a prerequisite (e.g., Variance) or a follow-up permit for this project.
        </p>
      ) : (
        <div className="u-display-flex u-flex-direction-column u-gap-0p4rem u-margin-bottom-0p75rem">
          {(permit.linked_permits || []).map((lp) => (
            <LinkedPermit key={lp.link_id} lp={lp} permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} />
          ))}
        </div>
      )}

      <LinkForm {...props} />
    </details>
  );
}
