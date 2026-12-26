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

import { api } from '../../../../core/api.js';
import { confirmAction } from '../../../../core/ConfirmDialog.jsx';

/**
 * Tell staff how many people publishing a post emails, and ask them to confirm. Returns the number they agreed to,
 * which the server checks, or null when they go back.
 */
export async function confirmEmailing(): Promise<number | null> {
  const { recipients } = await api<{ recipients: number }>('/api/notices/recipients');
  const agreed = await confirmAction({
    title: recipients === 1 ? 'Email 1 subscriber?' : `Email ${recipients} subscribers?`,
    message: recipients
      ? 'Publishing this post sends it to everyone signed up for News, Notices & Bids. A sent email cannot be recalled.'
      : 'Publishing this post emails nobody now: no one is signed up for News, Notices & Bids, or outgoing email is off.',
    confirmLabel: recipients ? 'Publish and Email' : 'Publish',
    cancelLabel: 'Go Back',
  });
  return agreed ? recipients : null;
}
