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

import { formatCents } from '../../core/money.js';
import { permitExpiryInfo } from './MyPermitsPage.jsx';
import { outstandingReviewTags } from './tabs/PermitWorkflowTab.jsx';
import { openDeadline } from './decisionDeadline.js';
import { rowsFor } from '../../core/filterChoices.js';
import type { FilterChoice } from '../../core/filterChoices.js';
import { CITY_ACTION_STATUSES, DECIDED_STATUSES, FINISHED_STATUSES } from './statuses.js';
import type { UserPayload } from '../../core/types.js';
import type { PermitSummary, ReviewTag } from './types.js';
import { inWords } from '../../core/words.js';
import { hasEveryWord } from '../../core/searchWords.js';

const STATUSES = [
  'submitted', 'under_review', 'needs_info', 'approved', 'issued', 'denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled',
];

type Viewer = Pick<UserPayload, 'username'> | null | undefined;

function isExpiring(p: PermitSummary) {
  return Boolean(permitExpiryInfo(p.expires_at)?.tone);
}

/** The reviews still wanted: a finished permit wants none, whatever its steps say. */
function openReviews(p: PermitSummary) {
  return FINISHED_STATUSES.includes(p.status) ? [] : outstandingReviewTags(p);
}

function isWaitingOn(p: PermitSummary, me?: Viewer) {
  const uname = me?.username || '';
  const tags = openReviews(p);
  const matchesStep = uname && tags.some((t: ReviewTag) => t.assignedTo === uname);
  const matchesAssigned = uname && p.assigned_to === uname && !DECIDED_STATUSES.includes(p.status);
  return Boolean(matchesStep || matchesAssigned);
}

/** The queue's filters: what is asked of a permit beyond its status, then the statuses. The server's are tested against the same tests/fixtures/permit_queue_filters.json. */
export const queueChoices = (me?: Viewer): FilterChoice<PermitSummary>[] => [
  { id: 'needs_action', label: 'Needs City Action', test: (p) => CITY_ACTION_STATUSES.includes(p.status) },
  { id: 'all', label: 'All' },
  ...(me?.username ? [{ id: 'waiting_on_me', label: 'Waiting on Me', test: (p: PermitSummary) => isWaitingOn(p, me) }] : []),
  { id: 'outstanding_review', label: 'Has Outstanding Review', test: (p) => openReviews(p).length > 0 },
  { id: 'statutory_clock', label: 'Has a Decision Deadline', test: (p) => Boolean(openDeadline(p)) },
  { id: 'expiring', label: 'Expiring Soon / Expired', test: isExpiring },
  { id: 'annual_license', label: 'Annual Licenses Only', test: (p) => p.permit_kind === 'annual_license' },
  ...STATUSES.map((id) => ({ id, label: inWords('permit_status', id), test: (p: PermitSummary) => p.status === id })),
];

/** The permits that the search box leaves. */
export function searchPermits(permits: PermitSummary[], search: string) {
  return permits.filter((p) => (
    hasEveryWord(search, p.permit_number, p.permit_type_name, p.permit_use_name, p.applicant_name, p.property_address, p.parcel_id)
  ));
}

/** The permits the queue shows, in the order it shows them. */
export function filterPermits(permits: PermitSummary[], statusFilter: string, search: string, me?: Viewer) {
  const rows = rowsFor(searchPermits(permits, search), queueChoices(me), statusFilter);
  // YYYY-MM-DD sorts as text.
  if (statusFilter === 'statutory_clock') return [...rows].sort((a, b) => openDeadline(a)!.date.localeCompare(openDeadline(b)!.date));
  // The server lists newest first; work is done oldest first.
  return ['needs_action', 'waiting_on_me'].includes(statusFilter) ? [...rows].reverse() : rows;
}

/**
 * The fees of the permits shown, written as dollars. The parts add up to the total: an overpayment is taken off,
 * and is left out, like the other rarer parts, when there is none.
 */
export function permitFeeTotals(filtered: Pick<PermitSummary, 'fee_summary'>[]) {
  let [total, paid, waived, unpaid, notCollected, overpaid] = [0, 0, 0, 0, 0, 0];
  for (const { fee_summary: s } of filtered) {
    total += Number(s?.fees_assessed_cents) || 0;
    paid += Number(s?.payments_cents) || 0;
    waived += Number(s?.waivers_cents) || 0;
    unpaid += Number(s?.balance_due_cents) || 0;
    notCollected += Number(s?.not_collected_cents) || 0;
    overpaid += Number(s?.overpaid_cents) || 0;
  }
  const parts = [`Paid: ${formatCents(paid)}`, `Unpaid: ${formatCents(unpaid)}`];
  if (waived) parts.push(`Waived: ${formatCents(waived)}`);
  if (notCollected) parts.push(`Not collected: ${formatCents(notCollected)}`);
  if (overpaid) parts.push(`Less overpaid: ${formatCents(overpaid)}`);
  return { total: formatCents(total), parts: parts.join(' · ') };
}
