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
import type { LinkedPermit as Link, PermitDetail, ShowToast } from '../detailTypes.js';

const DIRECTIONS: Record<string, string> = { prerequisite: 'Prerequisite (Must Approve First)', enables: 'Enables Follow-Up Permit' };

interface Panel {
  permit: PermitDetail; busy: boolean; setBusy: (busy: boolean) => void; onUpdated?: (permit: PermitDetail) => void; showToast: ShowToast;
}

interface Linking {
  linkCandidates: Pick<PermitDetail, 'id' | 'permit_number' | 'permit_type_name' | 'property_address' | 'status'>[];
  linkError: unknown;
  setLinkError: (error: unknown) => void;
  linkTargetId: string;
  setLinkTargetId: (id: string) => void;
  linkRel: string;
  setLinkRel: (relationship: string) => void;
}

function LinkedPermit({ lp, permit, busy, setBusy, onUpdated, showToast }: Panel & { lp: Link }) {
  const dirLabel = DIRECTIONS[lp.direction] || 'Related Project Permit';
  return (
    <div
      key={lp.link_id}
      className="item-row"
    >
      <div>
        <span className="badge neutral tag">{dirLabel}</span>
        <strong>{lp.permit_number}</strong> — {lp.permit_type_name}{lp.permit_use_name ? ` (${lp.permit_use_name})` : ''}{' '}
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
            const updated = await api<PermitDetail>(`/api/permits/${permit.id}/links/${lp.link_id}`, { method: 'DELETE' });
            onUpdated?.(updated);
            showToast('Link removed', 'ok');
          } catch (err) {
            showToast((err as Error).message, 'error');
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
}: Panel & Linking) {
  return (
    <form
      className="row inline-entry"
      onSubmit={async (e) => {
        e.preventDefault();
        setLinkError(null);
        if (!linkTargetId) return;
        setBusy(true);
        try {
          const updated = await api<PermitDetail>(`/api/permits/${permit.id}/links`, {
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
      <div className="field field-wide">
        <label htmlFor="permitdetailworkspace-relationship">Relationship</label>
        <select id="permitdetailworkspace-relationship" name="relationship" value={linkRel} onChange={(e) => setLinkRel(e.target.value)}>
          <option value="enabled_by">Requires Prerequisite Permit (e.g. Variance)</option>
          <option value="enables">Enables Follow-Up Permit (e.g. Building Permit)</option>
          <option value="related">Related Project Permit</option>
        </select>
      </div>
      <div className="field field-wide">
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

export default function LinkedPermits(props: Panel & Linking) {
  const { permit, busy, setBusy, onUpdated, showToast } = props;
  return (
    <details open={(permit.linked_permits || []).length > 0} className="divided-section">
      <summary className="disclosure-summary">
        Linked &amp; Prerequisite Permits ({(permit.linked_permits || []).length})
      </summary>
      {(permit.linked_permits || []).length === 0 ? (
        <p className="muted card-intro">
          No linked permits yet. Link a prerequisite (e.g., Variance) or a follow-up permit for this project.
        </p>
      ) : (
        <div className="item-stack">
          {(permit.linked_permits || []).map((lp) => (
            <LinkedPermit key={lp.link_id} lp={lp} permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} />
          ))}
        </div>
      )}

      <LinkForm {...props} />
    </details>
  );
}
