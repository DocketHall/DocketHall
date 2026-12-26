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

import React, { type Dispatch, type FormEventHandler, type Ref, type SetStateAction } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { todayIso } from '../../core/api.js';
import type { ComplianceForm } from './types.js';

export const PROGRAM_TYPES = [
  'Rental Housing',
  'Short-Term Rental (STR)',
  'Commercial Fire Safety',
  'Backflow / FOG',
  'Other',
];

interface ComplianceProgramFormProps {
  form: ComplianceForm;
  setForm: Dispatch<SetStateAction<ComplianceForm>>;
  editId?: number | null;
  headingRef?: Ref<HTMLHeadingElement>;
  saveError?: unknown;
  busy?: boolean;
  onSubmit: FormEventHandler<HTMLFormElement>;
  onCancel: () => void;
}

/** Registers a property for recurring inspection, or changes its program. */
export default function ComplianceProgramForm({ form, setForm, editId, headingRef, saveError, busy, onSubmit, onCancel }: ComplianceProgramFormProps) {
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{editId ? 'Edit Compliance Program' : 'Register Property for Recurring Inspection'}</h2>
      <form onSubmit={onSubmit}>
        <FormError error={saveError} fields={{ program_type: 'cp-type', property_address: 'cp-addr', parcel_id: 'cp-parcel', unit_count: 'cp-units', owner_name: 'cp-owner', local_agent_name: 'cp-agent', local_agent_phone: 'cp-phone', local_agent_email: 'cp-email', cycle_months: 'cp-cycle', last_inspected_date: 'cp-last', next_inspection_date: 'cp-next', status: 'cp-status', inspector: 'cp-insp', certificate_number: 'cp-cert', notes: 'cp-notes' }} />
        <div className="row gap-below">
          <div className="field field-md">
            <label htmlFor="cp-type">Program Type</label>
            <select id="cp-type" value={form.program_type} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, program_type: value })); }}>
              {PROGRAM_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <div className="field field-main">
            <label htmlFor="cp-addr">Property Address (required)</label>
            <input id="cp-addr" required placeholder="e.g. 312 Cedar Lane" value={form.property_address} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, property_address: value })); }} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-parcel">Parcel ID</label>
            <input id="cp-parcel" value={form.parcel_id} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, parcel_id: value })); }} />
          </div>
          <div className="field field-short">
            <label htmlFor="cp-units">Units</label>
            <input id="cp-units" type="number" min="1" value={form.unit_count} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, unit_count: value })); }} />
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="cp-owner">Property Owner</label>
            <input id="cp-owner" value={form.owner_name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, owner_name: value })); }} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-agent">Local Agent / Manager</label>
            <input id="cp-agent" value={form.local_agent_name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, local_agent_name: value })); }} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-phone">Agent Phone</label>
            <input id="cp-phone" type="tel" autoComplete="off" maxLength={40} value={form.local_agent_phone} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, local_agent_phone: value })); }} />
          </div>
          <div className="field field-md">
            <label htmlFor="cp-email">Agent Email</label>
            <input id="cp-email" type="email" autoComplete="email" value={form.local_agent_email} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, local_agent_email: value })); }} />
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-short">
            <label htmlFor="cp-cycle">Cycle (Months)</label>
            <select id="cp-cycle" value={form.cycle_months} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, cycle_months: Number(value) })); }}>
              <option value={6}>6 Months</option>
              <option value={12}>12 Months</option>
              <option value={24}>24 Months</option>
              <option value={36}>36 Months</option>
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-last">Last Inspected</label>
            <input id="cp-last" type="date" max={todayIso()} value={form.last_inspected_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, last_inspected_date: value })); }} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-next">Next Inspection Due</label>
            <input id="cp-next" type="date" value={form.next_inspection_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, next_inspection_date: value })); }} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-status">Program Status</label>
            <select id="cp-status" value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
              <option value="active">Active</option>
              <option value="non_compliant">Non-Compliant</option>
              <option value="suspended">Suspended</option>
              <option value="inactive">Inactive</option>
            </select>
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="cp-insp">Assigned Inspector</label>
            <input id="cp-insp" value={form.inspector} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, inspector: value })); }} />
          </div>
          <div className="field field-sm">
            <label htmlFor="cp-cert">Certificate #</label>
            <input id="cp-cert" placeholder="Auto on Pass" value={form.certificate_number} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, certificate_number: value })); }} />
          </div>
          <div className="field field-main">
            <label htmlFor="cp-notes">Notes</label>
            <input id="cp-notes" value={form.notes} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, notes: value })); }} />
          </div>
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={busy}>
            {busy ? 'Saving…' : (editId ? 'Save Program' : 'Add Program')}
          </BusyButton>
          {editId && (
            <button type="button" className="btn" onClick={onCancel}>
              Cancel
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
