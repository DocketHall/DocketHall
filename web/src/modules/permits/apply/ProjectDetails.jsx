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

import React from 'react';
import Field from '../../../core/Field.jsx';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';
import { permitName, prerequisiteChoices } from './prerequisites.js';

function PrerequisiteField({ form, labels }) {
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

export default function ProjectDetails({ form, isReq, labels, isAnnualLicense, showValue, selectedType }) {
  const {
    correcting, projectName, projectDesc, estValue, customData,
    setProjectName, setProjectDesc, setEstValue, setCustomData,
  } = form;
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
        <Field label={labels.estimated_value} required={isReq('estimated_value')} hint="One amount in dollars. Your best estimate is fine.">
          <input id="perm-value" name="estimated_value" inputMode="decimal" maxLength={500} placeholder="e.g. $15,000" value={estValue} onChange={(e) => setEstValue(e.target.value)} />
        </Field>
      )}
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

      {(selectedType?.custom_fields || []).length > 0 && (
        <CustomFieldsRenderer
          fields={selectedType.custom_fields}
          value={customData}
          onChange={setCustomData}
        />
      )}
    </>
  );
}
