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
import FormError from '../../../core/FormError.jsx';
import { todayIso } from '../../../core/api.js';
import type { FormEvent } from 'react';
import type { NovDraft } from './caseForms.js';

export default function NovForm({ novForm, setNovForm, onSubmit, busy, error }: {
  novForm: NovDraft;
  setNovForm: (draft: NovDraft) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  busy: boolean;
  error: unknown;
}) {
  return (
    <form
      onSubmit={onSubmit}
      className="box-error box-pad list-grid"
    >
      <strong>Issue Notice of Violation</strong>
      <p className="muted small-text flush">
        First save the case with the ordinance cited and the property or person named.
      </p>
      <div className="field-row">
        <label>
          <div className="muted small-text">Issuing Official (required)</div>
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
          <div className="muted small-text">Date of Violation (required)</div>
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
          <div className="muted small-text">Compliance Deadline (≤ 60 days) (required)</div>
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
        <div className="muted small-text">Observed Violation (required)</div>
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
        <div className="muted small-text">Required Compliance Action (required)</div>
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
        {busy ? 'Issuing…' : 'Confirm & Issue Notice of Violation'}
      </BusyButton>
      <FormError error={error} />
    </form>
  );
}
