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

import type { AbuttingOwner, PermitDetail } from '../detailTypes.js';

const TEXT_FIELDS = [
  'complete_date', 'extension_notice_date', 'zoning_district', 'neighbor_notice_sent_date', 'planning_commission_date', 'public_hearing_date',
  'council_hearing_date', 'hearing_time', 'hearing_place', 'hearing_comments_to', 'conditions_of_approval',
] as const;

export type PlanForm = Record<(typeof TEXT_FIELDS)[number], string> & {
  extended_60_days: boolean;
  decision_days: string;
  decision_days_extended: string;
  abutting_owners: AbuttingOwner[];
};

/** The planning case as its form holds it. */
export function buildPlanForm(permit: PermitDetail): PlanForm {
  const saved = permit.planning_data || {};
  return {
    // fromEntries forgets the names; every one of TEXT_FIELDS is there.
    ...Object.fromEntries(TEXT_FIELDS.map((key) => [key, saved[key] || ''])) as Record<(typeof TEXT_FIELDS)[number], string>,
    extended_60_days: Boolean(saved.extended_60_days),
    decision_days: String(saved.decision_days ?? ''),
    decision_days_extended: String(saved.decision_days_extended ?? ''),
    abutting_owners: Array.isArray(saved.abutting_owners) ? saved.abutting_owners : [],
  };
}
