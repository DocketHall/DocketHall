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

import React from 'react';
import { formatDateOnly } from '../../../core/api.js';
import { formatTime12h } from '../../../core/format.js';
import type { PlanningData } from '../detailTypes.js';

/** What the applicant sees of the planning case. */
export default function PlanningFacts({ plan }: { plan: PlanningData }) {
  return (
    <div className="record-facts">
      <div><strong>Zoning District:</strong> {plan.zoning_district || '—'}</div>
      <div><strong>Application Complete Date:</strong> {formatDateOnly(plan.complete_date, '—')}</div>
      <div><strong>Planning Commission Date:</strong> {formatDateOnly(plan.planning_commission_date, '—')}</div>
      <div><strong>Public Hearing Date:</strong> {formatDateOnly(plan.public_hearing_date, '—')}</div>
      {plan.hearing_time && <div><strong>Hearing Time:</strong> {formatTime12h(plan.hearing_time)}</div>}
      {plan.hearing_place && <div><strong>Hearing Place:</strong> {plan.hearing_place}</div>}
      <div><strong>City Council Date:</strong> {formatDateOnly(plan.council_hearing_date, '—')}</div>
      {plan.conditions_of_approval && (
        <div className="gap-above-sm">
          <strong>Conditions of Approval:</strong>
          <p className="muted flush">{plan.conditions_of_approval}</p>
        </div>
      )}
    </div>
  );
}
