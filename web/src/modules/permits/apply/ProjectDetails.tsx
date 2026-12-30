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

import React, { useState } from 'react';
import Field from '../../../core/Field.jsx';
import MoreDetails from '../../../core/MoreDetails.jsx';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';
import { projectValueProblem } from '../permitFees.js';
import { permitName, prerequisiteChoices } from './prerequisites.js';
import type { PermitType } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';

function PrerequisiteField({ form, labels }: { form: ApplicationForm; labels: Labels }) {
  const { prerequisitePermitId, setPrerequisitePermitId } = form;
  return (
    <Field label={`${labels.prerequisite_permit_id} (optional)`}>
      <select
        id="perm-prereq"
        name="prerequisite_permit_id"
        value={prerequisitePermitId}
        onChange={(e) => setPrerequisitePermitId(e.target.value)}
      >
        <option value="">None (standalone permit)</option>
        {prerequisiteChoices(form).map((c) => <option key={c.id} value={String(c.id)}>{permitName(c)}</option>)}
      </select>
    </Field>
  );
}

export default function ProjectDetails({ form, isReq, labels, isAnnualLicense, showValue, selectedType, error }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels; isAnnualLicense: boolean; showValue?: boolean; selectedType?: PermitType | null; error?: unknown;
}) {
  const {
    correcting, prerequisitePermitId, projectName, projectDesc, estValue, customData,
    setProjectName, setProjectDesc, setEstValue, setCustomData,
  } = form;
  // Said on leaving the field, not while the amount is still being typed.
  const [valueLeft, setValueLeft] = useState(false);
  const valueProblem = valueLeft ? projectValueProblem(estValue) : '';
  const valueHint = valueProblem
    ? <span className="error-msg" role="alert">{valueProblem}</span>
    : 'One amount in dollars. Your best estimate is fine.';
  return (
    <>
      <Field label={labels.project_description} required={isReq('project_description')}>
        <textarea
          id="perm-desc"
          name="project_description"
          rows={3}
          maxLength={20000}
          placeholder={isAnnualLicense ? 'e.g., 12 ft blue rowboat, registration number…' : 'e.g., 183 Wildwood Ave — Replace 12x16 rear cedar deck, 10 ft from back lot line'}
          value={projectDesc}
          onChange={(e) => setProjectDesc(e.target.value)}
        />
      </Field>
      {showValue && (
        <Field label={labels.estimated_value} required={isReq('estimated_value')} hint={valueHint}>
          <input
            id="perm-value"
            name="estimated_value"
            inputMode="decimal"
            maxLength={500}
            placeholder="e.g. $15,000"
            value={estValue}
            aria-invalid={valueProblem ? true : undefined}
            onChange={(e) => setEstValue(e.target.value)}
            onBlur={() => setValueLeft(true)}
          />
        </Field>
      )}
      <MoreDetails label="More details (project name, permit that comes first)" open={Boolean(projectName || prerequisitePermitId)} error={error} fields={['project_name', 'prerequisite_permit_id']}>
      <Field label={`${labels.project_name} (optional, groups related permits)`}>
        <input
          id="perm-project-name"
          name="project_name"
          maxLength={500}
          placeholder="e.g. 2026 Smith Lakeside Garage & Variance"
          value={projectName}
          onChange={(e) => setProjectName(e.target.value)}
        />
      </Field>
      {!correcting && <PrerequisiteField form={form} labels={labels} />}
      </MoreDetails>

      {(selectedType?.custom_fields || []).length > 0 && (
        <CustomFieldsRenderer
          fields={selectedType!.custom_fields} // the line above found some
          value={customData}
          onChange={setCustomData}
        />
      )}
    </>
  );
}
