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

import type { PermitStatus } from './detailTypes.js';

// The server's lists, in modules/permits/schema.py: FINISHED_STATUSES is FINISHED_PERMIT_STATUSES, and so on.
// tests/rules/test_permit_rules.py compares each one here with the server's.

/** The city looks at the application. */
export const REVIEW_STATUSES: string[] = ['submitted', 'under_review'] satisfies PermitStatus[];

/** The city has the next step. */
export const CITY_ACTION_STATUSES: string[] = ['submitted', 'under_review', 'approved'] satisfies PermitStatus[];

/** Nothing is decided yet. */
export const UNDECIDED_STATUSES: string[] = ['submitted', 'under_review', 'needs_info'] satisfies PermitStatus[];

/** A permit with one of these is over: it is not open work. */
export const FINISHED_STATUSES: string[] = ['denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled'] satisfies PermitStatus[];

/** Nor does one with these wait for a decision. */
export const DECIDED_STATUSES: string[] = [
  'approved', 'issued', 'denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled',
] satisfies PermitStatus[];

/** Checkout refuses these. A closed or expired permit can still pay what it owes. */
export const UNPAYABLE_STATUSES: string[] = ['draft', 'denied', 'revoked', 'withdrawn', 'cancelled'] satisfies PermitStatus[];

export const REVOCABLE_STATUSES: string[] = ['approved', 'issued'] satisfies PermitStatus[];

/** A missing document still holds the application. */
export const NOT_ISSUED_STATUSES = ['draft', ...UNDECIDED_STATUSES, 'approved'];

/** An entry of the activity log, where a change of status is kept as its stored words: "Status -> needs_info". */
export function codesInWords(entry: string): string {
  return entry.replace(/\b(under_review|needs_info|in_progress|revisions_required)\b/g, (code) => code.replace('_', ' '))
    .replace(/-> na\b/g, '-> not applicable');
}
