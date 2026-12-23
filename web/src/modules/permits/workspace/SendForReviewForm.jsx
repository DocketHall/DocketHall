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

function StaffChoices({ staffUsers, sendUserIds, setSendUserIds }) {
  if (staffUsers.length === 0) {
    return <div className="muted u-font-size-0p84rem">No active staff users configured.</div>;
  }
  return (
    <div role="group" aria-labelledby="send-review-staff" className="u-display-flex u-flex-wrap-wrap u-gap-0p45rem-0p85rem">
      {staffUsers.map((u) => {
        const checked = sendUserIds.includes(u.id);
        const lbl = u.title ? `${u.title} (${u.username})` : `${u.username} (${u.role})`;
        const lacksPerm = u.can_manage_permits === false;
        return (
          <label key={u.id} className="u-display-inline-flex u-align-items-center u-gap-0p35rem u-font-size-0p86rem u-cursor-pointer">
            <input
              type="checkbox"
              className="u-width-auto"
              checked={checked}
              onChange={() => setSendUserIds((prev) => (
                checked ? prev.filter((id) => id !== u.id) : [...prev, u.id]
              ))}
            />
            <span>{lbl}</span>
            {lacksPerm && <span className="muted u-font-size-0p76rem">(no permit access)</span>}
          </label>
        );
      })}
    </div>
  );
}

function MissingPermission({ staffUsers, sendUserIds }) {
  const missingPermUsers = staffUsers.filter((u) => sendUserIds.includes(u.id) && u.can_manage_permits === false);
  if (!missingPermUsers.length) return null;
  return (
    <div
      role="alert"
      className="u-background-amber-50 u-border-1px-solid-amber-500 u-color-amber-800 u-border-radius-6px u-padding-0p5rem-0p75rem u-font-size-0p84rem u-margin-bottom-0p65rem"
    >
      <strong>Missing Permit Permission:</strong>{' '}
      {missingPermUsers.map((u) => u.username).join(', ')}{' '}
      {missingPermUsers.length === 1 ? 'does' : 'do'} not have{' '}
      <strong>Building &amp; Zoning Permits (permits.manage)</strong> permission and will not be able to open or update this permit until an admin grants it in{' '}
      <a href="/app/users" className="u-color-amber-800 u-text-decoration-underline">Users</a>.
    </div>
  );
}

export default function SendForReviewForm({
  permit, staffUsers, onUpdated, showToast, sendError, setSendError, sendUserIds, setSendUserIds,
  sendMsg, setSendMsg, sendBusy, setSendBusy, setSendReviewOpen,
}) {
  return (
    <form
      className="card u-margin-bottom-0p75rem u-background-slate-50 u-border-1px-solid-blue-200"
      onSubmit={async (e) => {
        e.preventDefault();
        setSendError(null);
        if (!sendUserIds.length) return;
        setSendBusy(true);
        try {
          const updated = await api(`/api/permits/${permit.id}/send-for-review`, {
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
      <div className="between u-margin-bottom-0p5rem">
        <strong className="u-font-size-0p95rem">Send Permit for Staff Review</strong>
        <button type="button" className="btn sm" onClick={() => setSendReviewOpen(false)}>Cancel</button>
      </div>
      <div className="field u-margin-bottom-0p65rem">
        <span id="send-review-staff" className="u-font-weight-600 u-font-size-0p86rem">Staff Member(s) *</span>
        <StaffChoices staffUsers={staffUsers} sendUserIds={sendUserIds} setSendUserIds={setSendUserIds} />
      </div>
      <MissingPermission staffUsers={staffUsers} sendUserIds={sendUserIds} />
      <div className="row u-align-items-flex-end u-gap-0p65rem">
        <div className="field u-flex-2 u-min-width-240px">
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
