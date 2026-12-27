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

import { counted } from './words.js';

export type ReminderResult = { sent_count: number; skipped_count?: number; unsent_count?: number };

/** What a batch of reminders did, and whether all of those with an address were queued. */
export function reminderSummary({ sent_count: sent, skipped_count: skipped, unsent_count: unsent }: ReminderResult) {
  if (!sent && !unsent) return { message: `There is nobody to email.${skipped ? ` Due, but without an email address: ${skipped}.` : ''}`, type: 'ok' as const };
  const notes = [skipped ? `${skipped} missing email` : '', unsent ? `${unsent} not sent: check outgoing email` : ''].filter(Boolean);
  return { message: `Sent ${counted(sent, 'reminder')}${notes.length ? ` (${notes.join(', ')})` : ''}`, type: unsent ? 'error' as const : 'ok' as const };
}
