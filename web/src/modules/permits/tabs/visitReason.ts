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

// The server starts a note with this when the applicant wrote it.
const APPLICANT_NOTE = 'From the applicant: ';

/**
 * Whether a visit that did not pass says nothing yet of what must be corrected. A copy of the server's `require_reason`,
 * for an inspector with no connection. Both are tested against tests/fixtures/visit_reasons.json.
 */
export function needsReason(result: string, checklist: { status?: string }[], notes: string): boolean {
  if (result !== 'failed' && result !== 'partial') return false;
  return !checklist.some((c) => c.status === 'fail') && !notes.split(APPLICANT_NOTE)[0].trim();
}
