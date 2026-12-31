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

import { useWatch } from 'react-hook-form';
import { ASSISTING_AGENCIES } from '../constants.jsx';
import LoadError from '../../../core/LoadError.jsx';
import { useCodeSections } from './useCodeSections.js';
import type { AppForm } from '../../../core/form.js';
import type { CaseEditForm } from './caseForms.js';
import { wordChoices } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';

/** Stages that only say again what the status says, so they are not chosen by hand. */
const STAGES_SET_BY_STATUS = ['formal_nov', 'closed'];

/** The short fields of a case. */
export default function CaseFields({ form }: { form: AppForm<CaseEditForm> }) {
  const { codeSections, codeLoad } = useCodeSections();
  const [sectionId, ordinance, stage] = useWatch({ control: form.control, name: ['code_section_id', 'ordinance_section', 'enforcement_stage'] });
  const linked = codeSections.find((s) => s.id === sectionId);
  return (
    <div className="field-row">
      <label>
        <div className="muted small-text">Property / Location</div>
        <input
          className="input"
          maxLength={300}
          {...form.register('subject_property_address')}
        />
      </label>
      <label>
        <div className="muted small-text">People Involved</div>
        <input
          className="input"
          maxLength={200}
          {...form.register('subject_person_name')}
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
            value={ordinance || linked?.label || ''}
            onChange={(e) => {
              const typed = e.target.value;
              form.set('ordinance_section', typed);
              form.set('code_section_id', codeSections.find((s) => s.label === typed)?.id || 0);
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
          {...form.register('status')}
        >
          <WordOptions kind="complaint_status" />
        </select>
      </label>
      <label>
        <div className="muted small-text">Assisting Agency</div>
        <select
          className="input"
          {...form.register('assisting_agency')}
        >
          {ASSISTING_AGENCIES.map((a) => <option key={a} value={a}>{a}</option>)}
        </select>
      </label>
      <label>
        <div className="muted small-text">Assigned Staff</div>
        <input
          className="input"
          {...form.register('assigned_to')}
        />
      </label>
      <label>
        <div className="muted small-text">Council / Board Meeting Date</div>
        <input
          type="date"
          className="input"
          {...form.register('council_meeting_date')}
        />
      </label>
      <div>
        <label>
          <div className="muted small-text">Enforcement Stage</div>
          <select
            className="input"
            aria-describedby="case-stage-hint"
            data-field="enforcement_stage"
            // Which choices there are depends on the stage, so the list and the value are drawn together.
            value={stage}
            onChange={(e) => form.set('enforcement_stage', e.target.value)}
          >
            {wordChoices('enforcement_stage').filter((st) => !STAGES_SET_BY_STATUS.includes(st.value) || st.value === stage).map((st) => (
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
          {...form.register('reinspection_date')}
        />
      </label>
      <label>
        <div className="muted small-text">Citation / Fine Amount</div>
        <input
          className="input"
          placeholder="e.g. $150.00"
          {...form.register('citation_amount')}
        />
      </label>
      {codeLoad.loadError && (
        <div className="row-full"><LoadError what="City code sections" onRetry={codeLoad.reload}>None can be searched until then.</LoadError></div>
      )}
    </div>
  );
}
