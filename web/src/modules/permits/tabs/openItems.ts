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

import { confirmAction } from '../../../core/ConfirmDialog.jsx';

/** Asks before a visit is passed with checklist items that were not marked Pass or N/A. */
export async function confirmOpenItems(name: string, checklist: { status?: string }[]): Promise<boolean> {
  const open = checklist.filter((c) => c.status !== 'pass' && c.status !== 'na').length;
  if (!open) return true;
  return Boolean(await confirmAction({
    title: 'Pass with checklist items open?',
    message: `${open} of ${checklist.length} checklist items of the ${name} inspection are not marked Pass or N/A.`,
    confirmLabel: 'Mark Passed Anyway',
    danger: true,
  }));
}

// The server starts a note with this when the applicant wrote it.
const APPLICANT_NOTE = 'From the applicant: ';

/** Whether a visit that did not pass says nothing yet of what must be corrected. The server asks the same. */
export function needsReason(result: string, checklist: { status?: string }[], notes: string): boolean {
  if (result !== 'failed' && result !== 'partial') return false;
  return !checklist.some((c) => c.status === 'fail') && !notes.split(APPLICANT_NOTE)[0].trim();
}
