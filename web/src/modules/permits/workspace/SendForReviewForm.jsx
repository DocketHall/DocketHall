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
    return <div className="muted" style={{ fontSize: '.84rem' }}>No active staff users configured.</div>;
  }
  return (
    <div role="group" aria-labelledby="send-review-staff" style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem .85rem' }}>
      {staffUsers.map((u) => {
        const checked = sendUserIds.includes(u.id);
        const lbl = u.title ? `${u.title} (${u.username})` : `${u.username} (${u.role})`;
        const lacksPerm = u.can_manage_permits === false;
        return (
          <label key={u.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.86rem', cursor: 'pointer' }}>
            <input
              type="checkbox"
              style={{ width: 'auto' }}
              checked={checked}
              onChange={() => setSendUserIds((prev) => (
                checked ? prev.filter((id) => id !== u.id) : [...prev, u.id]
              ))}
            />
            <span>{lbl}</span>
            {lacksPerm && <span className="muted" style={{ fontSize: '.76rem' }}>(no permit access)</span>}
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
      style={{
        background: '#fffbeb',
        border: '1px solid #f59e0b',
        color: '#92400e',
        borderRadius: '6px',
        padding: '.5rem .75rem',
        fontSize: '.84rem',
        marginBottom: '.65rem',
      }}
    >
      <strong>Missing Permit Permission:</strong>{' '}
      {missingPermUsers.map((u) => u.username).join(', ')}{' '}
      {missingPermUsers.length === 1 ? 'does' : 'do'} not have{' '}
      <strong>Building &amp; Zoning Permits (permits.manage)</strong> permission and will not be able to open or update this permit until an admin grants it in{' '}
      <a href="/app/users" style={{ color: '#92400e', textDecoration: 'underline' }}>Users</a>.
    </div>
  );
}

export default function SendForReviewForm({
  permit, staffUsers, onUpdated, showToast, sendError, setSendError, sendUserIds, setSendUserIds,
  sendMsg, setSendMsg, sendBusy, setSendBusy, setSendReviewOpen,
}) {
  return (
    <form
      className="card"
      style={{ marginBottom: '.75rem', background: '#f8fafc', border: '1px solid #bfdbfe' }}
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
      <div className="between" style={{ marginBottom: '.5rem' }}>
        <strong style={{ fontSize: '.95rem' }}>Send Permit for Staff Review</strong>
        <button type="button" className="btn sm" onClick={() => setSendReviewOpen(false)}>Cancel</button>
      </div>
      <div className="field" style={{ marginBottom: '.65rem' }}>
        <span id="send-review-staff" style={{ fontWeight: 600, fontSize: '.86rem' }}>Staff Member(s) *</span>
        <StaffChoices staffUsers={staffUsers} sendUserIds={sendUserIds} setSendUserIds={setSendUserIds} />
      </div>
      <MissingPermission staffUsers={staffUsers} sendUserIds={sendUserIds} />
      <div className="row" style={{ alignItems: 'flex-end', gap: '.65rem' }}>
        <div className="field" style={{ flex: 2, minWidth: '240px' }}>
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
