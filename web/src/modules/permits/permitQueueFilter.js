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

/** Statuses where the city has something to do; keep in step with _QUEUE_FILTER_SQL in routes.py. */
export const NEEDS_ACTION = ['submitted', 'under_review', 'approved'];

function isExpiring(p) {
  const exp = permitExpiryInfo(p.expires_at);
  return Boolean(exp) && exp.cls !== 'muted';
}

function isWaitingOn(p, me) {
  const uname = me?.username || '';
  const tags = outstandingReviewTags(p);
  const matchesStep = uname && tags.some((t) => t.assignedTo === uname);
  const matchesAssigned = uname && p.assigned_to === uname && !['approved', 'issued', 'denied', 'closed'].includes(p.status);
  return Boolean(matchesStep || matchesAssigned);
}

/** The queue filters that are not permit statuses. */
const QUEUE_FILTERS = {
  expiring: isExpiring,
  statutory_clock: (p) => Boolean(p.statutory_clock?.started),
  annual_license: (p) => p.permit_kind === 'annual_license',
  waiting_on_me: isWaitingOn,
  needs_action: (p) => NEEDS_ACTION.includes(p.status),
  outstanding_review: (p) => outstandingReviewTags(p).length > 0,
};

function matchesStatus(p, statusFilter, me) {
  if (Object.hasOwn(QUEUE_FILTERS, statusFilter)) return QUEUE_FILTERS[statusFilter](p, me);
  return statusFilter === 'all' || p.status === statusFilter;
}

/** The permits the queue shows, in the order it shows them. */
export function filterPermits(permits, statusFilter, search, me) {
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

/** Assessed, paid and unpaid fees of the permits shown, written as dollars. */
export function permitFeeTotals(filtered) {
  let total = 0;
  let paid = 0;
  let unpaid = 0;
  for (const { fee_summary: s } of filtered) {
    total += (Number(s?.fees_assessed_cents) || 0) / 100;
    paid += (Number(s?.payments_cents) || 0) / 100;
    unpaid += (Number(s?.balance_due_cents) || 0) / 100;
  }
  const fmt = (v) => v.toLocaleString(undefined, { style: 'currency', currency: 'USD' });
  return { total: fmt(total), paid: fmt(paid), unpaid: fmt(unpaid) };
}
