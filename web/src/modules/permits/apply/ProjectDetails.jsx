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
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import CustomFieldsRenderer from '../CustomFieldsRenderer.jsx';

function PrerequisiteField({ form }) {
  const { prerequisitePermitId, setPrerequisitePermitId, savedPrerequisite, linkCandidates, draftId } = form;
  return (
    <div className="field" style={{ flex: 1 }}>
      <label htmlFor="perm-prereq">Prerequisite / Enabling Permit (optional)</label>
      <select
        id="perm-prereq"
        value={prerequisitePermitId}
        onChange={(e) => setPrerequisitePermitId(e.target.value)}
      >
        <option value="">None (standalone permit)</option>
        {[
          ...(savedPrerequisite && !linkCandidates.some((c) => c.id === savedPrerequisite.permit_id)
            ? [{ ...savedPrerequisite, id: savedPrerequisite.permit_id }] : []),
          ...linkCandidates.filter((c) => c.id !== draftId),
        ].map((c) => (
          <option key={c.id} value={String(c.id)}>
            {c.permit_number} — {c.permit_type_name} ({formatStatusLabel(c.status)}){c.project_name ? ` [${c.project_name}]` : ''}
          </option>
        ))}
      </select>
    </div>
  );
}

export default function ProjectDetails({ form, isReq, isAnnualLicense, selectedType }) {
  const { correcting, projectName, projectDesc, customData, setProjectName, setProjectDesc, setCustomData } = form;
  return (
    <>
      <div className="row" style={{ marginBottom: '.85rem' }}>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor="perm-project-name">Project Name (optional, groups related permits)</label>
          <input
            id="perm-project-name"
            placeholder="e.g. 2026 Smith Lakeside Garage & Variance"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
          />
        </div>
        {!correcting && <PrerequisiteField form={form} />}
      </div>

      <div className="field" style={{ marginBottom: '.85rem' }}>
        <label htmlFor="perm-desc">
          {isAnnualLicense ? 'Vessel / Item Details (make, color, length, notes)' : 'Project Description / Scope of Work'}{isReq('project_description') ? ' (required)' : ''}
        </label>
        <textarea
          id="perm-desc"
          rows={3}
          required={isReq('project_description')}
          placeholder={isAnnualLicense ? 'e.g., 12 ft blue rowboat, registration number…' : 'e.g., 183 Wildwood Ave — Replace 12x16 rear cedar deck, 10 ft from back lot line'}
          value={projectDesc}
          onChange={(e) => setProjectDesc(e.target.value)}
        />
      </div>

      {(selectedType?.custom_fields || []).length > 0 && (
        <div style={{ marginBottom: '1rem' }}>
          <CustomFieldsRenderer
            fields={selectedType.custom_fields}
            value={customData}
            onChange={setCustomData}
          />
        </div>
      )}
    </>
  );
}
