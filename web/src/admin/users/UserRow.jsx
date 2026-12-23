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
import { InlineEditable } from '../../core/InlineEditable.jsx';
import { ROLE_LABELS, api, formatDate } from '../../core/api.js';
import UserActions from './UserActions.jsx';
import UserGrantsCell from './UserGrantsCell.jsx';

export default function UserRow({ user: u, me, loadUsers, permByKey, openGrantsModal, changeRole, showPassword }) {
  const isSelf = me && u.id === me.id;
  return (
    <tr>
        <td data-label="User">
          {(() => {
            const fullName = [u.first_name, u.last_name].filter(Boolean).join(' ');
            const legacyUsername = u.username && u.username !== u.email ? u.username : '';
            if (fullName) {
              return (
                <>
                  <div>{fullName}</div>
                  {legacyUsername && (
                    <div className="muted" style={{ fontSize: '.78rem' }}>{legacyUsername}</div>
                  )}
                </>
              );
            }
            return legacyUsername ? <span>{legacyUsername}</span> : <span className="muted">—</span>;
          })()}
          <InlineEditable
            value={u.title || ''}
            placeholder="Add department / title…"
            title={`Click to edit department / title for ${u.username}`}
            onSave={async (next) => {
              await api(`/api/users/${u.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ title: next }),
              });
              await loadUsers();
            }}
          />
        </td>
        <td data-label="Email">
          <InlineEditable
            value={u.email || ''}
            placeholder="Add email…"
            title={`Click to edit email for ${u.username}`}
            onSave={async (next) => {
              await api(`/api/users/${u.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ email: next }),
              });
              await loadUsers();
            }}
          />
          {u.email && (
            <span
              className="badge"
              style={{
                marginLeft: '.35rem',
                fontSize: '.72rem',
                ...(u.email_verified
                  ? { background: 'var(--cd-green-100)', color: 'var(--cd-green-800)' }
                  : { background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }),
              }}
            >
              {u.email_verified ? 'Verified' : 'Unverified'}
            </span>
          )}
        </td>
        <td data-label="User Type">
          {u.role === 'admin' ? (
            ROLE_LABELS.admin
          ) : (
            <select
              value={u.role}
              aria-label={`User type for ${u.username}`}
              style={{ padding: '.25rem .45rem', fontSize: '.85rem' }}
              onChange={(e) => changeRole(u, e.target.value)}
            >
              <option value="council_member">Council Member</option>
              <option value="admin_staff">Administrative Staff</option>
              <option value="non_admin_staff">Non-Administrative Staff</option>
              <option value="applicant">Applicant / Citizen</option>
              <option value="read_only">Read-Only</option>
            </select>
          )}
        </td>
      <UserGrantsCell user={u} permByKey={permByKey} openGrantsModal={openGrantsModal} />
        <td data-label="Status">
          <span className={`badge ${u.is_active ? 'active' : 'disabled'}`}>
            {u.is_active ? 'Active' : 'Disabled'}
          </span>
          {u.totp_enabled && <span className="badge" title="Two-factor sign-in is on" style={{ marginLeft: '.35rem' }}>2FA</span>}
          <div className="muted" style={{ fontSize: '.8rem', marginTop: '.2rem' }}>{u.last_login_at ? `Last login ${formatDate(u.last_login_at)}` : 'Never signed in'}</div>
        </td>
      <td data-label="Actions">
        <UserActions user={u} isSelf={isSelf} loadUsers={loadUsers} showPassword={showPassword} />
      </td>
    </tr>
  );
}
