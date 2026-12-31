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
import Tag from '../../core/Tag.jsx';
import { InlineEditable } from '../../core/InlineEditable.jsx';
import { ROLE_LABELS, api, formatDate } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import SelectThenApply from '../../core/SelectThenApply.jsx';
import UserActions from './UserActions.jsx';
import UserGrantsCell from './UserGrantsCell.jsx';
import type { UserPayload } from '../../core/types.js';
import type { CatalogPermission, DirectoryUser, TemporaryPassword } from './types.js';

export interface UserRowProps {
  user: DirectoryUser;
  me?: UserPayload;
  permByKey: Map<string, CatalogPermission>;
  openGrantsModal: (user: DirectoryUser) => void;
  changeRole: (user: DirectoryUser, role: string) => void;
  showPassword: (banner: TemporaryPassword) => void;
}

export default function UserRow({ user: u, me, permByKey, openGrantsModal, changeRole, showPassword }: UserRowProps) {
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
                    <div className="muted small-text">{legacyUsername}</div>
                  )}
                </>
              );
            }
            return legacyUsername ? <div>{legacyUsername}</div> : <div className="muted">—</div>;
          })()}
          <InlineEditable
            value={u.title || ''}
            placeholder="Add department / title…"
            title={`Click to edit department / title for ${u.username}`}
            onSave={async (next: string) => {
              await api(`/api/users/${u.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ title: next }),
              });
              await refresh('/api/users');
            }}
          />
        </td>
        <td data-label="Email">
          <InlineEditable
            value={u.email || ''}
            placeholder="Add email…"
            title={`Click to edit email for ${u.username}`}
            onSave={async (next: string) => {
              await api(`/api/users/${u.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ email: next }),
              });
              await refresh('/api/users');
            }}
          />
          {u.email && (
            <Tag tone={u.email_verified ? 'ok' : 'warn'} className="gap-left">{u.email_verified ? 'Verified' : 'Unverified'}</Tag>
          )}
        </td>
        <td data-label="User Type">
          {u.role === 'admin' ? (
            ROLE_LABELS.admin
          ) : (
            <SelectThenApply
              value={u.role}
              label={`User type for ${u.username}`}
              action="Change"
              className="text-xs"
              onApply={(role) => changeRole(u, role)}
            >
              <option value="council_member">Council Member</option>
              <option value="admin_staff">Administrative Staff</option>
              <option value="non_admin_staff">Non-Administrative Staff</option>
              <option value="applicant">Applicant / Citizen</option>
              <option value="read_only">Read-Only</option>
            </SelectThenApply>
          )}
        </td>
      <UserGrantsCell user={u} permByKey={permByKey} openGrantsModal={openGrantsModal} />
        <td data-label="Status">
          <Tag tone={u.is_active ? 'ok' : 'danger'}>
            {u.is_active ? 'Active' : 'Disabled'}
          </Tag>
          {u.totp_enabled && <Tag className="gap-left" title="Two-factor sign-in is on">2FA</Tag>}
          <div className="muted help-text">{u.last_login_at ? `Last login ${formatDate(u.last_login_at)}` : 'Never signed in'}</div>
        </td>
      <td data-label="Actions">
        <UserActions user={u} isSelf={isSelf} showPassword={showPassword} />
      </td>
    </tr>
  );
}
