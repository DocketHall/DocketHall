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

import BusyButton from '../../../core/BusyButton.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { api, todayIso } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { withTold } from '../../../core/mailStatus.js';
import { useToast } from '../../../core/toast.jsx';
import { emptyNov } from './caseForms.js';
import type { ApplyCase } from './useCaseSelection.js';
import type { UserPayload } from '../../../core/types.js';
import type { Complaint } from '../types.js';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

type CaseBasis = Pick<Complaint, 'ordinance_section' | 'code_section_id' | 'subject_property_address' | 'subject_person_name'>;

/** The case fields a notice cannot do without that are still blank on the saved case. */
function missingForNotice(c: CaseBasis): string[] {
  const missing: string[] = [];
  if (!c.ordinance_section?.trim() && !c.code_section_id) missing.push('Ordinance Section');
  if (!c.subject_property_address?.trim() && !c.subject_person_name?.trim()) missing.push('Property / Location, or People Involved');
  return missing;
}

/** Draws nothing until `shown`, and keeps what was typed when it is closed again. */
export default function NovForm({ selected, applyCase, me, shown, onIssued }: {
  selected: Complaint;
  applyCase: ApplyCase;
  me?: UserPayload | null;
  shown: boolean;
  onIssued: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: emptyNov(me),
    blankAfter: true,
    send: ({ violation_date, violation_time, ...notice }) => api<StaffComplaintOut>(`/api/complaints/${selected.id}/nov`, {
      method: 'POST',
      body: JSON.stringify({ ...notice, violation_datetime: [violation_date, violation_time].filter(Boolean).join('T') }),
    }),
    done: async (updated) => {
      applyCase(updated);
      onIssued();
      showToast(withTold('Notice of Violation issued', updated), 'ok');
      await refresh('/api/complaints');
    },
  });
  if (!shown) return null;
  const missing = missingForNotice(selected);
  if (missing.length > 0) {
    return (
      <div className="box-error box-pad list-grid" role="status">
        <strong>This case is not ready for a notice</strong>
        <p className="flush">A notice must name the ordinance, and the property or the person. Fill in these fields on the case above, then select Save Case:</p>
        <ul className="flush">
          {missing.map((field) => <li key={field}>{field}</li>)}
        </ul>
      </div>
    );
  }
  return (
    <Form of={form} className="box-error box-pad list-grid" fields={{ violation_datetime: 'nov-violation-date' }}>
      <strong>Issue Notice of Violation</strong>
      <p className="muted small-text flush">
        This records the notice and makes its PDF. Print and deliver it yourself: the owner is not emailed. Whoever complained is emailed that a notice was issued.
      </p>
      <div className="field-row">
        <label>
          <div className="muted small-text">Issuing Official<RequiredMark /></div>
          <input
            className="input"
            required
            placeholder="Name and title"
            {...form.register('issuing_official')}
          />
        </label>
        <label>
          <div className="muted small-text">Date of Violation<RequiredMark /></div>
          <input
            id="nov-violation-date"
            type="date"
            className="input"
            required
            max={todayIso()}
            {...form.register('violation_date')}
          />
        </label>
        <label>
          <div className="muted small-text">Time of Violation (if known)</div>
          <input
            type="time"
            className="input"
            {...form.register('violation_time')}
          />
        </label>
        <label>
          <div className="muted small-text">Compliance Deadline<RequiredMark /></div>
          <input
            type="date"
            className="input"
            required
            {...form.register('compliance_deadline')}
          />
        </label>
      </div>
      <label>
        <div className="muted small-text">Observed Violation<RequiredMark /></div>
        <textarea
          className="input"
          rows={3}
          maxLength={5000}
          required
          aria-describedby="nov-observed-hint"
          {...form.register('observed_violation')}
        />
      </label>
      <p id="nov-observed-hint" className="muted small-text flush">
        Printed on the notice. Say what the city saw, in your own words. Do not copy the complaint: its words can reveal who complained.
      </p>
      <label>
        <div className="muted small-text">Required Compliance Action<RequiredMark /></div>
        <textarea
          className="input"
          rows={2}
          required
          {...form.register('required_action')}
        />
      </label>
      <BusyButton type="submit" className="btn danger" busy={form.busy}>
        {form.busy ? 'Issuing…' : 'Issue This Notice'}
      </BusyButton>
    </Form>
  );
}
