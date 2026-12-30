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
import { counted } from '../../../core/words.js';
import type { StatutoryClockData } from '../detailTypes.js';
import type { PlanForm } from './PermitPlanningTab.jsx';

/** What a blank box means for this permit. */
function typeHas(days: number | null | undefined, none: string) {
  return days ? `Leave blank for the ${counted(days, 'day')} of its permit type.` : none;
}

/** How long the city has to decide on this permit, and its extension. */
export default function DeadlineFields({ planForm, setPlanForm, clock }: {
  planForm: PlanForm; setPlanForm: (change: (form: PlanForm) => PlanForm) => void; clock?: StatutoryClockData;
}) {
  const typed = Number(planForm.decision_days_extended);
  const total = typed > 0 ? typed : clock?.type_days_extended;
  return (
    <>
      <div className="row form-row align-top">
        <div className="field field-md">
          <label htmlFor="permitplanningtab-decision-days">Days to Decide on This Permit</label>
          <input id="permitplanningtab-decision-days" inputMode="numeric" maxLength={10} aria-describedby="permitplanningtab-decision-days-hint" value={planForm.decision_days} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, decision_days: value })); }} />
          <span id="permitplanningtab-decision-days-hint" className="muted fine-print">{typeHas(clock?.type_days, 'Its permit type has no deadline.')} 0 means no deadline.</span>
        </div>
        <div className="field field-md">
          <label htmlFor="permitplanningtab-decision-days-extended">Total Days if Extended</label>
          <input id="permitplanningtab-decision-days-extended" inputMode="numeric" maxLength={10} aria-describedby="permitplanningtab-decision-days-extended-hint" value={planForm.decision_days_extended} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, decision_days_extended: value })); }} />
          <span id="permitplanningtab-decision-days-extended-hint" className="muted fine-print">{typeHas(clock?.type_days_extended, 'Its permit type cannot be extended.')}</span>
        </div>
      </div>
      <div className="cluster-section">
        <label className="check-label">
          <input
            id="permitplanningtab-extended"
            type="checkbox"
            checked={planForm.extended_60_days}
            onChange={(e) => { const { checked } = e.target; setPlanForm((f) => ({ ...f, extended_60_days: checked })); }}
          />
          <span>Extension Notice Sent{total ? ` (${counted(total, 'Day')} in Total)` : ''}</span>
        </label>
        {planForm.extended_60_days && (
          <div className="field field-short">
            <label htmlFor="permitplanningtab-extension-notice-date">Extension Notice Date</label>
            <input id="permitplanningtab-extension-notice-date" type="date" value={planForm.extension_notice_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, extension_notice_date: value })); }} />
          </div>
        )}
      </div>
    </>
  );
}
