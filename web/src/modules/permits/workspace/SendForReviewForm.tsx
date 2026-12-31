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


import { withTold } from '../../../core/mailStatus.js';
import RequiredMark from '../../../core/RequiredMark.jsx';
import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PermitDetail, ShowToast, StaffUser } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

interface Chosen {
  staffUsers: StaffUser[]; sendUserIds: number[];
}

function StaffChoices({ staffUsers, sendUserIds, setSendUserIds }: Chosen & { setSendUserIds: Dispatch<SetStateAction<number[]>> }) {
  if (staffUsers.length === 0) {
    return <div className="muted fine-print">No active staff can manage permits. Give somebody the permission under Users.</div>;
  }
  return (
    <div role="group" aria-labelledby="send-review-staff" className="check-list">
      {staffUsers.map((u) => {
        const checked = sendUserIds.includes(u.id);
        const lbl = u.title ? `${u.title} (${u.username})` : `${u.username} (${u.role})`;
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
          </label>
        );
      })}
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
          const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/send-for-review`, {
            method: 'POST',
            body: JSON.stringify({ user_ids: sendUserIds, message: sendMsg.trim() }),
          });
          setSendMsg('');
          setSendUserIds([]);
          setSendReviewOpen(false);
          onUpdated(updated);
          showToast(withTold('Permit sent for review', updated), 'ok');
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
        <span id="send-review-staff" className="field-label">Staff Members<RequiredMark spoken /></span>
        <StaffChoices staffUsers={staffUsers} sendUserIds={sendUserIds} setSendUserIds={setSendUserIds} />
      </div>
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
