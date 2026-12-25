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
import { api } from '../../../core/api.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PermitDetail, ShowToast, StaffUser } from '../detailTypes.js';

interface Chosen {
  staffUsers: StaffUser[]; sendUserIds: number[];
}

function StaffChoices({ staffUsers, sendUserIds, setSendUserIds }: Chosen & { setSendUserIds: Dispatch<SetStateAction<number[]>> }) {
  if (staffUsers.length === 0) {
    return <div className="muted fine-print">No active staff users configured.</div>;
  }
  return (
    <div role="group" aria-labelledby="send-review-staff" className="check-list">
      {staffUsers.map((u) => {
        const checked = sendUserIds.includes(u.id);
        const lbl = u.title ? `${u.title} (${u.username})` : `${u.username} (${u.role})`;
        const lacksPerm = u.can_manage_permits === false;
        return (
          <label key={u.id} className="check-label">
            <input
              type="checkbox"
              checked={checked}
              onChange={() => setSendUserIds((prev) => (
                checked ? prev.filter((id) => id !== u.id) : [...prev, u.id]
              ))}
            />
            <span>{lbl}</span>
            {lacksPerm && <span className="muted fine-print">(no permit access)</span>}
          </label>
        );
      })}
    </div>
  );
}

function MissingPermission({ staffUsers, sendUserIds }: Chosen) {
  const missingPermUsers = staffUsers.filter((u) => sendUserIds.includes(u.id) && u.can_manage_permits === false);
  if (!missingPermUsers.length) return null;
  return (
    <div
      role="alert"
      className="notice warning"
    >
      <strong>Missing Permit Permission:</strong>{' '}
      {missingPermUsers.map((u) => u.username).join(', ')}{' '}
      {missingPermUsers.length === 1 ? 'does' : 'do'} not have{' '}
      <strong>Building &amp; Zoning Permits (permits.manage)</strong> permission and will not be able to open or update this permit until an admin grants it in{' '}
      <a href="/app/users">Users</a>.
    </div>
  );
}

export default function SendForReviewForm({
  permit, staffUsers, onUpdated, showToast, sendError, setSendError, sendUserIds, setSendUserIds,
  sendMsg, setSendMsg, sendBusy, setSendBusy, setSendReviewOpen,
}: Chosen & {
  permit: PermitDetail;
  onUpdated: (permit: PermitDetail) => void;
  showToast: ShowToast;
  sendError: unknown;
  setSendError: (error: unknown) => void;
  setSendUserIds: Dispatch<SetStateAction<number[]>>;
  sendMsg: string;
  setSendMsg: (message: string) => void;
  sendBusy: boolean;
  setSendBusy: (busy: boolean) => void;
  setSendReviewOpen: (open: boolean) => void;
}) {
  return (
    <form
      className="box-info box-pad gap-below"
      onSubmit={async (e) => {
        e.preventDefault();
        setSendError(null);
        if (!sendUserIds.length) return;
        setSendBusy(true);
        try {
          const updated = await api<PermitDetail>(`/api/permits/${permit.id}/send-for-review`, {
            method: 'POST',
            body: JSON.stringify({ user_ids: sendUserIds, message: sendMsg.trim() }),
          });
          setSendMsg('');
          setSendUserIds([]);
          setSendReviewOpen(false);
          onUpdated(updated);
          showToast('Permit sent for review', 'ok');
        } catch (err) {
          setSendError(err);
        } finally {
          setSendBusy(false);
        }
      }}
    >
      <FormError error={sendError} />
      <div className="between gap-below-sm">
        <strong>Send Permit for Staff Review</strong>
        <button type="button" className="btn sm" onClick={() => setSendReviewOpen(false)}>Cancel</button>
      </div>
      <div className="field form-block">
        <span id="send-review-staff" className="field-label">Staff Member(s) *</span>
        <StaffChoices staffUsers={staffUsers} sendUserIds={sendUserIds} setSendUserIds={setSendUserIds} />
      </div>
      <MissingPermission staffUsers={staffUsers} sendUserIds={sendUserIds} />
      <div className="row inline-entry">
        <div className="field field-wide">
          <label htmlFor="send-review-msg">Optional Message (logged &amp; emailed with permit link)</label>
          <input
            id="send-review-msg"
            placeholder="e.g. Please review driveway setback on site plan"
            value={sendMsg}
            onChange={(e) => setSendMsg(e.target.value)}
          />
        </div>
        <BusyButton type="submit" className="btn sm primary" busy={sendBusy || !sendUserIds.length}>
          {sendBusy ? 'Sending…' : `Send & Notify${sendUserIds.length > 1 ? ` (${sendUserIds.length})` : ''}`}
        </BusyButton>
      </div>
    </form>
  );
}
