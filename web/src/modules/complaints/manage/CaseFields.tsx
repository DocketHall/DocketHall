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

import { ASSISTING_AGENCIES } from '../constants.jsx';
import LoadError from '../../../core/LoadError.jsx';
import type { useCodeSections } from './useCodeSections.js';
import type { CaseEditForm } from './caseForms.js';
import type { CodeSection } from '../types.js';
import { wordChoices } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';

/** Stages that only say again what the status says, so they are not chosen by hand. */
const STAGES_SET_BY_STATUS = ['formal_nov', 'closed'];

/** The short fields of a case. */
export default function CaseFields({ editForm, setEditForm, codeSections, codeLoad }: {
  editForm: CaseEditForm;
  setEditForm: (form: CaseEditForm) => void;
  codeSections: CodeSection[];
  codeLoad: ReturnType<typeof useCodeSections>['codeLoad'];
}) {
  const linked = codeSections.find((s) => s.id === editForm.code_section_id);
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
        <div className="muted small-text">People Involved</div>
        <input
          className="input"
          maxLength={200}
          data-field="subject_person_name"
          value={editForm.subject_person_name}
          onChange={(e) => setEditForm({ ...editForm, subject_person_name: e.target.value })}
        />
      </label>
      <div>
        <label>
          <div className="muted small-text">Ordinance Section</div>
          <input
            className="input"
            maxLength={200}
            data-field="ordinance_section"
            list="case-code-sections"
            aria-describedby="case-ordinance-hint"
            value={editForm.ordinance_section || linked?.label || ''}
            onChange={(e) => {
              const typed = e.target.value;
              setEditForm({ ...editForm, ordinance_section: typed, code_section_id: codeSections.find((s) => s.label === typed)?.id || 0 });
            }}
          />
          <datalist id="case-code-sections">
            {codeSections.map((sec) => <option key={sec.id} value={sec.label} />)}
          </datalist>
        </label>
        <div className="muted small-text" id="case-ordinance-hint">
          Type a section number or words to search the City Code, or write the ordinance in your own words.
        </div>
      </div>
      <label>
        <div className="muted small-text">Status</div>
        <select
          className="input"
          data-field="status"
          value={editForm.status}
          onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
        >
          <WordOptions kind="complaint_status" />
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
      <div>
        <label>
          <div className="muted small-text">Enforcement Stage</div>
          <select
            className="input"
            data-field="enforcement_stage"
            aria-describedby="case-stage-hint"
            value={editForm.enforcement_stage}
            onChange={(e) => setEditForm({ ...editForm, enforcement_stage: e.target.value })}
          >
            {wordChoices('enforcement_stage').filter((st) => !STAGES_SET_BY_STATUS.includes(st.value) || st.value === editForm.enforcement_stage).map((st) => (
              <option key={st.value} value={st.value}>{st.value === 'intake' ? 'No step taken yet' : st.label}</option>
            ))}
          </select>
        </label>
        <div className="muted small-text" id="case-stage-hint">A step beyond the status. A notice or closing the case sets this itself.</div>
      </div>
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
      {codeLoad.loadError && (
        <div className="row-full"><LoadError what="City code sections" onRetry={codeLoad.reload}>None can be searched until then.</LoadError></div>
      )}
    </div>
  );
}
