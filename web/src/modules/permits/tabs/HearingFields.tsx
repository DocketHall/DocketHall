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
import type { PlanForm } from './PermitPlanningTab.jsx';

/** When and where the public hearing is, and where neighbors can write. Printed on the notice letters. */
export default function HearingFields({ planForm, setPlanForm }: {
  planForm: PlanForm; setPlanForm: (change: (form: PlanForm) => PlanForm) => void;
}) {
  return (
    <div className="row form-row">
      <div className="field field-sm">
        <label htmlFor="permitplanningtab-hearing-time">Hearing Time</label>
        <input id="permitplanningtab-hearing-time" type="time" value={planForm.hearing_time} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, hearing_time: value })); }} />
      </div>
      <div className="field field-grow">
        <label htmlFor="permitplanningtab-hearing-place">Hearing Place</label>
        <textarea id="permitplanningtab-hearing-place" rows={2} maxLength={500} placeholder="Room, building and street address" value={planForm.hearing_place} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, hearing_place: value })); }} />
      </div>
      <div className="field field-grow">
        <label htmlFor="permitplanningtab-hearing-comments-to">Send Written Comments To</label>
        <textarea id="permitplanningtab-hearing-comments-to" rows={2} maxLength={500} aria-describedby="permitplanningtab-hearing-comments-hint" placeholder="Mailing address or email" value={planForm.hearing_comments_to} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, hearing_comments_to: value })); }} />
        <div id="permitplanningtab-hearing-comments-hint" className="muted help-text">Leave blank to use the city&apos;s office address.</div>
      </div>
    </div>
  );
}
