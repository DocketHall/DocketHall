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
import FormError from '../../../core/FormError.jsx';
import { todayIso } from '../../../core/api.js';
import type { FormEvent } from 'react';
import type { NovDraft } from './caseForms.js';
import type { Complaint } from '../types.js';

type CaseBasis = Pick<Complaint, 'ordinance_section' | 'code_section_id' | 'subject_property_address' | 'subject_person_name'>;

/** The case fields a notice cannot do without that are still blank on the saved case. */
function missingForNotice(c: CaseBasis): string[] {
  const missing: string[] = [];
  if (!c.ordinance_section?.trim() && !c.code_section_id) missing.push('Ordinance Section');
  if (!c.subject_property_address?.trim() && !c.subject_person_name?.trim()) missing.push('Property / Location, or Person(s) Involved');
  return missing;
}

export default function NovForm({ selected, novForm, setNovForm, onSubmit, busy, error }: {
  selected: CaseBasis;
  novForm: NovDraft;
  setNovForm: (draft: NovDraft) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  busy: boolean;
  error: unknown;
}) {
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
    <form
      onSubmit={onSubmit}
      className="box-error box-pad list-grid"
    >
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
            data-field="issuing_official"
            value={novForm.issuing_official}
            onChange={(e) => setNovForm({ ...novForm, issuing_official: e.target.value })}
          />
        </label>
        <label>
          <div className="muted small-text">Date of Violation<RequiredMark /></div>
          <input
            type="date"
            className="input"
            required
            max={todayIso()}
            data-field="violation_datetime"
            value={novForm.violation_date}
            onChange={(e) => setNovForm({ ...novForm, violation_date: e.target.value })}
          />
        </label>
        <label>
          <div className="muted small-text">Time of Violation (if known)</div>
          <input
            type="time"
            className="input"
            value={novForm.violation_time}
            onChange={(e) => setNovForm({ ...novForm, violation_time: e.target.value })}
          />
        </label>
        <label>
          <div className="muted small-text">Compliance Deadline (≤ 60 days)<RequiredMark /></div>
          <input
            type="date"
            className="input"
            required
            data-field="compliance_deadline"
            value={novForm.compliance_deadline}
            onChange={(e) => setNovForm({ ...novForm, compliance_deadline: e.target.value })}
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
          data-field="observed_violation"
          value={novForm.observed_violation}
          onChange={(e) => setNovForm({ ...novForm, observed_violation: e.target.value })}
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
          data-field="required_action"
          value={novForm.required_action}
          onChange={(e) => setNovForm({ ...novForm, required_action: e.target.value })}
        />
      </label>
      <BusyButton type="submit" className="btn danger" busy={busy}>
        {busy ? 'Issuing…' : 'Issue This Notice'}
      </BusyButton>
      <FormError error={error} />
    </form>
  );
}
