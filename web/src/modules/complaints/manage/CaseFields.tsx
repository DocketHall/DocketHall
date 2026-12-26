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

import { ASSISTING_AGENCIES, COMPLAINT_STATUSES, ENFORCEMENT_STAGES } from '../constants.jsx';
import type { CaseEditForm } from './caseForms.js';
import type { CodeSection } from '../types.js';

/** The short fields of a case. */
export default function CaseFields({ editForm, setEditForm, codeSections, codeSectionsFailed }: {
  editForm: CaseEditForm;
  setEditForm: (form: CaseEditForm) => void;
  codeSections: CodeSection[];
  codeSectionsFailed: boolean;
}) {
  return (
    <div className="field-row">
      <label>
        <div className="muted small-text">Property / Location</div>
        <input
          className="input"
          maxLength={300}
          data-field="subject_property_address"
          value={editForm.subject_property_address}
          onChange={(e) => setEditForm({ ...editForm, subject_property_address: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Owner or Person Named</div>
        <input
          className="input"
          maxLength={200}
          data-field="subject_person_name"
          value={editForm.subject_person_name}
          onChange={(e) => setEditForm({ ...editForm, subject_person_name: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Ordinance Section</div>
        <input
          className="input"
          maxLength={200}
          data-field="ordinance_section"
          value={editForm.ordinance_section}
          onChange={(e) => setEditForm({ ...editForm, ordinance_section: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Status</div>
        <select
          className="input"
          data-field="status"
          value={editForm.status}
          onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
        >
          {COMPLAINT_STATUSES.map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
      </label>
      <label>
        <div className="muted small-text">Assisting Agency</div>
        <select
          className="input"
          data-field="assisting_agency"
          value={editForm.assisting_agency}
          onChange={(e) => setEditForm({ ...editForm, assisting_agency: e.target.value })}
        >
          {ASSISTING_AGENCIES.map((a) => <option key={a} value={a}>{a}</option>)}
        </select>
      </label>
      <label>
        <div className="muted small-text">Assigned Staff</div>
        <input
          className="input"
          data-field="assigned_to"
          value={editForm.assigned_to}
          onChange={(e) => setEditForm({ ...editForm, assigned_to: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Council / Board Meeting Date</div>
        <input
          type="date"
          className="input"
          data-field="council_meeting_date"
          value={editForm.council_meeting_date}
          onChange={(e) => setEditForm({ ...editForm, council_meeting_date: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Enforcement Stage</div>
        <select
          className="input"
          data-field="enforcement_stage"
          value={editForm.enforcement_stage}
          onChange={(e) => setEditForm({ ...editForm, enforcement_stage: e.target.value })}
        >
          {ENFORCEMENT_STAGES.map((st) => (
            <option key={st.value} value={st.value}>{st.label}</option>
          ))}
        </select>
      </label>
      <label>
        <div className="muted small-text">Next Reinspection Date</div>
        <input
          type="date"
          className="input"
          data-field="reinspection_date"
          value={editForm.reinspection_date}
          onChange={(e) => setEditForm({ ...editForm, reinspection_date: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Citation / Fine Amount</div>
        <input
          className="input"
          placeholder="e.g. $150.00"
          data-field="citation_amount"
          value={editForm.citation_amount}
          onChange={(e) => setEditForm({ ...editForm, citation_amount: e.target.value })}
        />
      </label>
      {codeSectionsFailed && (
        <div role="status" className="muted row-full">
          City code sections could not be loaded, so none can be linked. Reload the page to try again.
        </div>
      )}
      {codeSections.length > 0 && (
        <label className="row-full">
          <div className="muted small-text">Link City Code Section (§)</div>
          <select
            className="input"
            data-field="code_section_id"
            value={editForm.code_section_id || 0}
            onChange={(e) => {
              const cid = Number(e.target.value) || 0;
              const sec = codeSections.find((s) => s.id === cid);
              setEditForm({
                ...editForm,
                code_section_id: cid,
                ordinance_section: sec ? sec.label : editForm.ordinance_section,
              });
            }}
          >
            <option value={0}>— Select Municipal Code Section (optional) —</option>
            {codeSections.map((sec) => (
              <option key={sec.id} value={sec.id}>{sec.optionLabel}</option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
