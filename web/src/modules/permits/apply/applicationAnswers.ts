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

import { moneyText } from '../../../core/money.js';
import { answerText } from '../customAnswers.js';
import { certification } from './applicationLabels.js';
import { permitName, prerequisiteChoices } from './prerequisites.js';
import type { PermitType, PermitUse } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';

const PERFORMED_BY: Record<string, string> = { contractor: 'Performed by Contractor', owner: 'Owner / Self-Performed' };

type Answer = [string, string | undefined];

interface Shown { labels: Labels; selectedType?: PermitType | null; showProperty: boolean }

function contractorAnswers(form: ApplicationForm, labels: Labels): Answer[] {
  const { performedBy, contractorName, contractorLicense } = form;
  return [
    ['Who will do the work?', PERFORMED_BY[performedBy]],
    ...(performedBy === 'contractor'
      ? [[labels.contractor_name, contractorName], [labels.contractor_license, contractorLicense]] satisfies Answer[] : []),
  ];
}

function projectAnswers(form: ApplicationForm, { labels, selectedType, showProperty }: Shown): Answer[] {
  const prerequisite = prerequisiteChoices(form).find((c) => String(c.id) === form.prerequisitePermitId);
  return [
    [labels.project_description, form.projectDesc],
    ...(showProperty ? [[labels.estimated_value, moneyText(form.estValue)]] satisfies Answer[] : []),
    [labels.project_name, form.projectName],
    ...(form.correcting ? [] : [[labels.prerequisite_permit_id, prerequisite ? permitName(prerequisite) : '']] satisfies Answer[]),
    ...(selectedType?.custom_fields || []).map((f): Answer => [f.label, answerText(f, form.customData?.[f.key])]),
  ];
}

/**
 * Every answer and file of an application, by section of the form, for the page that shows them before
 * they are sent. Each answer is `[label, text]`; empty text means nothing was answered.
 */
export function applicationAnswers(
  form: ApplicationForm,
  { labels, selectedType, selectedUse, showProperty, forSomeoneElse }: Shown & { selectedUse?: PermitUse | null; forSomeoneElse: boolean },
): { id: string; title: string; fixed?: boolean; answers: Answer[] }[] {
  const files = [
    ...form.draftDocs.map((d): Answer => [d.item || d.category, d.name]),
    ...form.queuedDocs.map((q): Answer => [q.item || q.category, q.file.name]),
  ];
  return [
    {
      id: 'permit',
      title: 'Permit',
      fixed: form.correcting, // the type cannot change once the city has the application
      answers: [[labels.permit_type_id, selectedType?.name], [labels.permit_use_id, selectedUse?.name]],
    },
    {
      id: 'applicant',
      title: 'Applicant',
      answers: [[labels.applicant_name, form.applicantName], [labels.applicant_email, form.applicantEmail], [labels.applicant_phone, form.applicantPhone]],
    },
    {
      id: 'property',
      title: 'Property',
      answers: [
        [labels.property_address, form.propertyAddress], [labels.building_name, form.buildingName], [labels.suite_name, form.suiteName],
        ...(showProperty ? [[labels.parcel_id, form.parcelId]] satisfies Answer[] : []),
      ],
    },
    ...(showProperty ? [{
      id: 'owner',
      title: 'Owner and Contractor',
      answers: [[labels.owner_name, form.ownerName] satisfies Answer, ...contractorAnswers(form, labels)],
    }] : []),
    { id: 'project', title: 'Project', answers: projectAnswers(form, { labels, selectedType, showProperty }) },
    { id: 'documents', title: 'Supporting Documents', answers: files.length ? files : [['Files', ''] satisfies Answer] },
    { id: 'certification', title: 'Certification', answers: [[certification(forSomeoneElse), form.acceptedTerms ? 'Yes' : 'No']] },
  ];
}
