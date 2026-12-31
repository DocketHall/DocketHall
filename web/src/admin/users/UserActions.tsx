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
import ActionMenu from '../../core/ActionMenu.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { DirectoryUser, TemporaryPassword } from './types.js';
import type { PasswordResetOut, VerificationSentOut } from '../../core/apiTypes/index.js';

interface UserActionsProps {
  user: DirectoryUser;
  isSelf: boolean | undefined;
  showPassword: (banner: TemporaryPassword) => void;
}

export default function UserActions({ user: u, isSelf, showPassword }: UserActionsProps) {
  const showToast = useToast();
  return (
      <ActionMenu
        label={`Actions for ${u.username}`}
        items={[
          {
            label: 'Send Verification Email',
            hidden: !u.is_active || !u.email || u.email_verified,
            onClick: async () => {
              try {
                const res = await api<VerificationSentOut>(`/api/users/${u.id}/send-verification-email`, { method: 'POST' });
                showToast(res?.message || `Verification link sent to ${u.email}`, 'ok');
                if (res?.already_verified) await refresh('/api/users');
              } catch (error) {
                showToast((error as Error).message || 'Failed to send verification email', 'error');
              }
            },
          },
          {
            label: 'Reset Password',
            hidden: isSelf || u.role === 'admin',
            onClick: async () => {
              if (!(await confirmAction({
                title: `Reset the password for "${u.username}"?`,
                message: 'Their current password stops working and they are signed out. You get a new one to give them.',
                confirmLabel: 'Reset Password',
                danger: true,
              }))) return;
              try {
                const res = await api<PasswordResetOut>(`/api/users/${u.id}/reset-password`, { method: 'POST' });
                showPassword({ username: res.username, password: res.generated_password });
              } catch (error) {
                showToast(`Password was not reset: ${(error as Error).message}`, 'error');
              }
            },
          },
          {
            label: u.is_active ? 'Disable' : 'Enable',
            hidden: isSelf,
            onClick: async () => {
              if (u.is_active && !(await confirmAction({
                title: `Disable "${u.username}"?`,
                message: 'They are signed out immediately and cannot sign in until enabled again.',
                confirmLabel: 'Disable User',
                danger: true,
              }))) return;
              try {
                await api(`/api/users/${u.id}`, {
                  method: 'PATCH',
                  body: JSON.stringify({ is_active: !u.is_active }),
                });
                await refresh('/api/users');
              } catch (error) {
                showToast(`"${u.username}" was not changed: ${(error as Error).message}`, 'error');
              }
            },
          },
          {
            label: 'Delete',
            hidden: isSelf || u.role === 'admin',
            danger: true,
            onClick: async () => {
              if (!(await confirmAction({
                title: `Delete the account of "${u.username}"?`,
                message: 'This cannot be undone.',
                confirmLabel: 'Delete User',
                danger: true,
              }))) return;
              try {
                await api(`/api/users/${u.id}`, { method: 'DELETE' });
                await refresh('/api/users');
              } catch (error) {
                showToast(`"${u.username}" was not deleted: ${(error as Error).message}`, 'error');
              }
            },
          },
        ]}
      />
  );
}
