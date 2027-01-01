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

import type { Ref } from 'react';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { todayIso } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import { useEntryForm } from './useRegister.js';
import type { ComplianceProgram } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';

export const PROGRAMS = '/api/permits/compliance-programs';

export const PROGRAM_TYPES = [
  'Rental Housing',
  'Short-Term Rental (STR)',
  'Commercial Fire Safety',
  'Backflow / FOG',
  'Other',
];

/** Every field holds text; `toSend` makes the numbers. */
const EMPTY_FORM = {
  program_type: 'Rental Housing',
  property_address: '',
  parcel_id: '',
  unit_count: '1',
  owner_name: '',
  local_agent_name: '',
  local_agent_phone: '',
  local_agent_email: '',
  cycle_months: '12',
  last_inspected_date: '',
  next_inspection_date: '',
  last_result: 'pending',
  inspector: '',
  certificate_number: '',
  status: 'active',
  notes: '',
};
type ComplianceForm = typeof EMPTY_FORM;

const FIELD_IDS = {
  program_type: 'cp-type',
  property_address: 'cp-addr',
  parcel_id: 'cp-parcel',
  unit_count: 'cp-units',
  owner_name: 'cp-owner',
  local_agent_name: 'cp-agent',
  local_agent_phone: 'cp-phone',
  local_agent_email: 'cp-email',
  cycle_months: 'cp-cycle',
  last_inspected_date: 'cp-last',
  next_inspection_date: 'cp-next',
  status: 'cp-status',
  inspector: 'cp-insp',
  certificate_number: 'cp-cert',
  notes: 'cp-notes',
};

/** "required" lets spaces through, so say what is wrong here. */
const check = (form: ComplianceForm) => (
  form.property_address.trim() ? null : validationError([{ loc: ['body', 'property_address'], msg: 'Enter the property address' }])
);

const toSend = (form: ComplianceForm) => ({
  unit_count: Math.max(1, Number(form.unit_count) || 1),
  cycle_months: Math.max(1, Number(form.cycle_months) || 12),
});

interface ComplianceProgramFormProps {
  editing: ComplianceProgram | null;
  headingRef: Ref<HTMLHeadingElement>;
  onSaved: () => void;
  onCancel: () => void;
}

/** Registers a property for recurring inspection, or changes its program. */
export default function ComplianceProgramForm({ editing, headingRef, onSaved, onCancel }: ComplianceProgramFormProps) {
  const form = useEntryForm({
    url: PROGRAMS, editing, emptyForm: EMPTY_FORM, check, toSend, onSaved,
    added: 'Compliance program added', updated: 'Compliance program updated',
  });
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{editing ? 'Edit Compliance Program' : 'Register Property for Recurring Inspection'}</h2>
      <Form of={form} fields={FIELD_IDS}>
        <div className="row gap-below">
          <div className="field field-md">
            <label htmlFor="cp-type">Program Type</label>
            <select id="cp-type" {...form.register('program_type')}>
              {PROGRAM_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <Field label="Property Address" className="field-main" required>
            <input id="cp-addr" placeholder="e.g. 312 Cedar Lane" {...form.register('property_address')} />
          </Field>
          <div className="field field-sm">
            <label htmlFor="cp-parcel">Parcel ID</label>
            <input id="cp-parcel" {...form.register('parcel_id')} />
          </div>
          <div className="field field-short">
            <label htmlFor="cp-units">Units</label>
            <input id="cp-units" type="number" min="1" {...form.register('unit_count')} />
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="cp-owner">Property Owner</label>
            <input id="cp-owner" {...form.register('owner_name')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-agent">Local Agent / Manager</label>
            <input id="cp-agent" {...form.register('local_agent_name')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-phone">Agent Phone</label>
            <input id="cp-phone" type="tel" autoComplete="off" maxLength={PHONE_LENGTH} {...form.register('local_agent_phone')} />
          </div>
          <div className="field field-md">
            <label htmlFor="cp-email">Agent Email</label>
            <input id="cp-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('local_agent_email')} />
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-short">
            <label htmlFor="cp-cycle">Cycle (Months)</label>
            <select id="cp-cycle" {...form.register('cycle_months')}>
              <option value={6}>6 Months</option>
              <option value={12}>12 Months</option>
              <option value={24}>24 Months</option>
              <option value={36}>36 Months</option>
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-last">Last Inspected</label>
            <input id="cp-last" type="date" max={todayIso()} {...form.register('last_inspected_date')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-next">Next Inspection Due</label>
            <input id="cp-next" type="date" {...form.register('next_inspection_date')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-status">Program Status</label>
            <select id="cp-status" {...form.register('status')}>
              <WordOptions kind="compliance_status" />
            </select>
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="cp-insp">Assigned Inspector</label>
            <input id="cp-insp" {...form.register('inspector')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-cert">Certificate #</label>
            <input id="cp-cert" placeholder="Auto on Pass" {...form.register('certificate_number')} />
          </div>
          <div className="field field-main">
            <label htmlFor="cp-notes">Notes</label>
            <input id="cp-notes" {...form.register('notes')} />
          </div>
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving…' : (editing ? 'Save Program' : 'Add Program')}
          </BusyButton>
          {editing && (
            <button type="button" className="btn" onClick={onCancel}>
              Cancel
            </button>
          )}
        </div>
      </Form>
    </div>
  );
}
