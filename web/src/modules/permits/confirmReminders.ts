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
import { confirmAction } from '../../core/ConfirmDialog.jsx';

interface RemindersDue { to_email: number; without_email: number }

/** Says how many people a batch of reminders emails, and asks. False too when there is nobody to email. */
export async function confirmReminders(path: string, showToast: (message: string, type?: 'ok' | 'error') => void): Promise<boolean> {
  const { to_email: count, without_email: missing } = await api<RemindersDue>(path);
  const skipped = missing ? ` ${missing} more ${missing === 1 ? 'is' : 'are'} due but ${missing === 1 ? 'has' : 'have'} no email address.` : '';
  if (!count) {
    showToast(`There is nobody to email.${skipped}`);
    return false;
  }
  return Boolean(await confirmAction({
    title: 'Send reminders now?',
    message: `This sends ${count} reminder email${count === 1 ? '' : 's'} at once.${skipped}`,
    confirmLabel: 'Send Reminders',
  }));
}
