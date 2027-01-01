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

import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import type { TemporaryPassword } from './types.js';
import type { NewStaffAccountOut } from '../../core/apiTypes/index.js';

const BLANK = { email: '', first_name: '', last_name: '', title: '', role: 'council_member', permissions: [] as string[], position: '' };

/** The Add User form. It lives in the page so that a half-filled form survives a change of tab. */
export function useNewUserForm({ onCreated }: { onCreated: (created: TemporaryPassword) => void }) {
  return useAppForm({
    values: BLANK,
    blankAfter: true,
    within: '/app/users',
    send: ({ email, first_name, last_name, title, role, permissions }) => api<NewStaffAccountOut>('/api/users', {
      method: 'POST',
      body: JSON.stringify({
        email: email.trim(), first_name: first_name.trim(), last_name: last_name.trim(), title: title.trim(), role, permissions,
      }),
    }),
    done: async (created) => {
      onCreated({ username: created.username, password: created.generated_password, invitedAt: created.invited ? created.email ?? '' : '' });
      await refresh('/api/users');
    },
  });
}

export type NewUserForm = ReturnType<typeof useNewUserForm>;
