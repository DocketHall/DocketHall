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
import type { FormEvent } from 'react';
import type { ReinspectionDraft } from './caseForms.js';
import type { Complaint } from '../types.js';
import { formatDateOnly } from '../../../core/format.js';

export default function ReinspectionForm({ selected, reinspForm, setReinspForm, onSubmit, busy, error }: {
  selected: Complaint;
  reinspForm: ReinspectionDraft;
  setReinspForm: (draft: ReinspectionDraft) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  busy: boolean;
  error: unknown;
}) {
  return (
    <form
      className="cluster-center"
      onSubmit={onSubmit}
    >
      <input
        aria-label={reinspForm.outcome === 'extended' ? 'New compliance deadline (required)' : 'Inspect date'}
        title={reinspForm.outcome === 'extended' ? 'New compliance deadline (required)' : 'Inspect date'}
        type="date"
        required={reinspForm.outcome === 'extended'}
        className="input fit-width"
        data-field="inspect_date"
        value={reinspForm.inspect_date}
        onChange={(e) => setReinspForm({ ...reinspForm, inspect_date: e.target.value })}
      />
      <select aria-label="Outcome"
        className="input fit-width"
        data-field="outcome"
        value={reinspForm.outcome}
        onChange={(e) => setReinspForm({ ...reinspForm, outcome: e.target.value })}
      >
        <option value="scheduled">Scheduled Reinspection</option>
        <option value="in_compliance">In Compliance</option>
        <option value="non_compliant">Still Non-Compliant</option>
        <option value="extended">Deadline Extended</option>
      </select>
      <label className="labelled-field">
        <span>Field observations / notes</span>
        <input aria-label="Field observations / notes"
          className="input"
          placeholder="Field observations / notes..."
          data-field="notes"
          value={reinspForm.notes}
          onChange={(e) => setReinspForm({ ...reinspForm, notes: e.target.value })}
        />
      </label>
      {reinspForm.outcome === 'in_compliance' && (
        <label className="icon-label small-text">
          <input
            type="checkbox"
            checked={reinspForm.resolve_if_compliant}
            onChange={(e) => setReinspForm({ ...reinspForm, resolve_if_compliant: e.target.checked })}
          />
          <span>Resolve case</span>
        </label>
      )}
      {reinspForm.outcome === 'extended' && (
        <span className="muted small-text">
          The date is the new deadline (current: {formatDateOnly(selected.nov_compliance_deadline || selected.reinspection_date, 'none')}).
        </span>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Log</BusyButton>
      <FormError error={error} />
    </form>
  );
}
