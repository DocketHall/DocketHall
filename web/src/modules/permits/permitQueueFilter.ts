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

import { permitExpiryInfo } from './MyPermitsPage.jsx';
import { outstandingReviewTags } from './tabs/PermitWorkflowTab.jsx';
import { DECIDED_STATUSES, FINISHED_STATUSES } from './statuses.js';
import type { UserPayload } from '../../core/types.js';
import type { PermitRecord, ReviewTag } from './types.js';

/** Statuses where the city has something to do; the server's CITY_ACTION_PERMIT_STATUSES, in modules/permits/schema.py. */
export const NEEDS_ACTION = ['submitted', 'under_review', 'approved'];

type Viewer = Pick<UserPayload, 'username'> | null | undefined;

function isExpiring(p: PermitRecord) {
  const exp = permitExpiryInfo(p.expires_at);
  return Boolean(exp && exp.cls !== 'muted');
}

/** The reviews still wanted: a finished permit wants none, whatever its steps say. */
function openReviews(p: PermitRecord) {
  return FINISHED_STATUSES.includes(p.status) ? [] : outstandingReviewTags(p);
}

function isWaitingOn(p: PermitRecord, me?: Viewer) {
  const uname = me?.username || '';
  const tags = openReviews(p);
  const matchesStep = uname && tags.some((t: ReviewTag) => t.assignedTo === uname);
  const matchesAssigned = uname && p.assigned_to === uname && !DECIDED_STATUSES.includes(p.status);
  return Boolean(matchesStep || matchesAssigned);
}

/** The queue filters that are not permit statuses. The server's are tested against the same tests/fixtures/permit_queue_filters.json. */
const QUEUE_FILTERS: Record<string, (p: PermitRecord, me?: Viewer) => boolean> = {
  expiring: isExpiring,
  statutory_clock: (p) => Boolean(p.statutory_clock?.started),
  annual_license: (p) => p.permit_kind === 'annual_license',
  waiting_on_me: isWaitingOn,
  needs_action: (p) => NEEDS_ACTION.includes(p.status),
  outstanding_review: (p) => openReviews(p).length > 0,
};

function matchesStatus(p: PermitRecord, statusFilter: string, me?: Viewer) {
  if (Object.hasOwn(QUEUE_FILTERS, statusFilter)) return QUEUE_FILTERS[statusFilter](p, me);
  return statusFilter === 'all' || p.status === statusFilter;
}

/** The permits the queue shows, in the order it shows them. */
export function filterPermits<T extends PermitRecord>(permits: T[], statusFilter: string, search: string, me?: Viewer) {
  const q = search.trim().toLowerCase();
  const rows = permits.filter((p) => {
    if (!matchesStatus(p, statusFilter, me)) return false;
    if (q) {
      const hay = `${p.permit_number} ${p.permit_type_name} ${p.permit_use_name} ${p.applicant_name} ${p.property_address} ${p.parcel_id}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  // The server lists newest first; work is done oldest first.
  return ['needs_action', 'waiting_on_me'].includes(statusFilter) ? rows.reverse() : rows;
}

/**
 * The fees of the permits shown, written as dollars. The parts add up to the total: an overpayment is taken off,
 * and is left out, like the other rarer parts, when there is none.
 */
export function permitFeeTotals(filtered: Pick<PermitRecord, 'fee_summary'>[]) {
  let [total, paid, waived, unpaid, notCollected, overpaid] = [0, 0, 0, 0, 0, 0];
  for (const { fee_summary: s } of filtered) {
    const assessed = Number(s?.fees_assessed_cents) || 0;
    total += assessed;
    paid += Number(s?.payments_cents) || 0;
    waived += Math.min(Number(s?.waivers_cents) || 0, assessed);
    unpaid += Number(s?.balance_due_cents) || 0;
    notCollected += Number(s?.not_collected_cents) || 0;
    overpaid += Number(s?.overpaid_cents) || 0;
  }
  const fmt = (cents: number) => (cents / 100).toLocaleString(undefined, { style: 'currency', currency: 'USD' });
  const parts = [`Paid: ${fmt(paid)}`, `Unpaid: ${fmt(unpaid)}`];
  if (waived) parts.push(`Waived: ${fmt(waived)}`);
  if (notCollected) parts.push(`Not collected: ${fmt(notCollected)}`);
  if (overpaid) parts.push(`Less overpaid: ${fmt(overpaid)}`);
  return { total: fmt(total), parts: parts.join(' · ') };
}
