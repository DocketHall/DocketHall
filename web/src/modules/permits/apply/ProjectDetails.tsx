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

import { useState } from 'react';
import Field from '../../../core/Field.jsx';
import MoreDetails from '../../../core/MoreDetails.jsx';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';
import { questionsFor } from '../customAnswers.js';
import { projectValueProblem } from '../permitFees.js';
import { permitName, prerequisiteChoices } from './prerequisites.js';
import type { PermitType, PermitUse } from '../detailTypes.js';
import type { Application, ApplicationForm, Draft, LinkCandidate } from './application.js';
import type { Labels } from './applicationLabels.js';

function PrerequisiteField({ form, chosen, choices, labels }: {
  form: ApplicationForm; chosen: string; choices: ReturnType<typeof prerequisiteChoices>; labels: Labels;
}) {
  return (
    <Field label={`${labels.prerequisite_permit_id} (optional)`}>
      <select
        id="perm-prereq"
        name="prerequisite_permit_id"
        value={chosen}
        onChange={(e) => form.set('prerequisite_permit_id', e.target.value)}
      >
        <option value="">None (standalone permit)</option>
        {choices.map((c) => <option key={c.id} value={String(c.id)}>{permitName(c)}</option>)}
      </select>
    </Field>
  );
}

export default function ProjectDetails({ form, answers, isReq, labels, isAnnualLicense, showValue, selectedType, selectedUse, draft, linkCandidates }: {
  form: ApplicationForm; answers: Application; isReq: (field: string) => boolean; labels: Labels; isAnnualLicense: boolean; showValue?: boolean;
  selectedType?: PermitType | null; selectedUse?: PermitUse | null; draft: Draft | null; linkCandidates: LinkCandidate[];
}) {
  const questions = questionsFor(selectedType, selectedUse);
  // Said on leaving the field, not while the amount is still being typed.
  const [valueLeft, setValueLeft] = useState(false);
  const valueProblem = valueLeft ? projectValueProblem(answers.estimated_value) : '';
  const valueHint = valueProblem
    ? <span className="error-msg" role="alert">{valueProblem}</span>
    : 'One amount in dollars. Your best estimate is fine.';
  return (
    <>
      <Field label={labels.project_description} required={isReq('project_description')}>
        <textarea
          id="perm-desc"
          rows={3}
          maxLength={20000}
          placeholder={isAnnualLicense ? 'e.g., 12 ft blue rowboat, registration number…' : 'e.g., 183 Wildwood Ave — Replace 12x16 rear cedar deck, 10 ft from back lot line'}
          {...form.register('project_description')}
        />
      </Field>
      {showValue && (
        <Field label={labels.estimated_value} required={isReq('estimated_value')} hint={valueHint}>
          <input
            id="perm-value"
            inputMode="decimal"
            maxLength={500}
            placeholder="e.g. $15,000"
            aria-invalid={valueProblem ? true : undefined}
            {...form.register('estimated_value', { onBlur: () => setValueLeft(true) })}
          />
        </Field>
      )}
      <MoreDetails label="More details (project name, permit that comes first)" open={Boolean(answers.project_name || answers.prerequisite_permit_id)} error={form.error} fields={['project_name', 'prerequisite_permit_id']}>
      <Field label={`${labels.project_name} (optional, groups related permits)`}>
        <input
          id="perm-project-name"
          maxLength={500}
          placeholder="e.g. 2026 Smith Lakeside Garage & Variance"
          {...form.register('project_name')}
        />
      </Field>
      {!draft?.correcting && <PrerequisiteField form={form} chosen={answers.prerequisite_permit_id} choices={prerequisiteChoices(draft, linkCandidates)} labels={labels} />}
      </MoreDetails>

      {questions.length > 0 && (
        <CustomFieldsRenderer
          fields={questions}
          value={answers.custom_data}
          onChange={(next) => form.set('custom_data', next)}
        />
      )}
    </>
  );
}
