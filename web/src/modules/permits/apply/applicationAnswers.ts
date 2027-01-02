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
import { answerText, questionsFor } from '../customAnswers.js';
import { certification } from './applicationLabels.js';
import { permitName, prerequisiteChoices } from './prerequisites.js';
import type { PermitType, PermitUse } from '../detailTypes.js';
import type { Application, Draft, LinkCandidate } from './application.js';
import type { Labels } from './applicationLabels.js';

const PERFORMED_BY: Record<string, string> = { contractor: 'Performed by Contractor', owner: 'Owner / Self-Performed' };

type Answer = [string, string | undefined];

interface Shown { labels: Labels; selectedType?: PermitType | null; selectedUse?: PermitUse | null; showProperty: boolean; draft: Draft | null; linkCandidates: LinkCandidate[] }

function contractorAnswers({ performed_by, contractor_name, contractor_license }: Application, labels: Labels): Answer[] {
  return [
    ['Who will do the work?', PERFORMED_BY[performed_by]],
    ...(performed_by === 'contractor'
      ? [[labels.contractor_name, contractor_name], [labels.contractor_license, contractor_license]] satisfies Answer[] : []),
  ];
}

function projectAnswers(application: Application, { labels, selectedType, selectedUse, showProperty, draft, linkCandidates }: Shown): Answer[] {
  const prerequisite = prerequisiteChoices(draft, linkCandidates).find((c) => String(c.id) === application.prerequisite_permit_id);
  return [
    [labels.project_description, application.project_description],
    ...(showProperty ? [[labels.estimated_value, moneyText(application.estimated_value)]] satisfies Answer[] : []),
    [labels.project_name, application.project_name],
    ...(draft?.correcting ? [] : [[labels.prerequisite_permit_id, prerequisite ? permitName(prerequisite) : '']] satisfies Answer[]),
    ...questionsFor(selectedType, selectedUse).map((f): Answer => [f.label, answerText(f, application.custom_data?.[f.key])]),
  ];
}

/**
 * Every answer and file of an application, by section of the form, for the page that shows them before
 * they are sent. Each answer is `[label, text]`; empty text means nothing was answered.
 */
export function applicationAnswers(
  application: Application,
  { labels, selectedType, selectedUse, showProperty, forSomeoneElse, draft, linkCandidates }: Shown & { forSomeoneElse: boolean },
): { id: string; title: string; fixed?: boolean; answers: Answer[] }[] {
  const files = [
    ...(draft?.documents || []).map((d): Answer => [d.item || d.category, d.name]),
    ...application.files.map((q): Answer => [q.item || q.category, q.file.name]),
  ];
  return [
    {
      id: 'permit',
      title: 'Permit',
      fixed: draft?.correcting, // the type cannot change once the city has the application
      answers: [[labels.permit_type_id, selectedType?.name], [labels.permit_use_id, selectedUse?.name]],
    },
    {
      id: 'applicant',
      title: 'Applicant',
      answers: [[labels.applicant_name, application.applicant_name], [labels.applicant_email, application.applicant_email], [labels.applicant_phone, application.applicant_phone]],
    },
    {
      id: 'property',
      title: 'Property',
      answers: [
        [labels.property_address, application.property_address], [labels.building_name, application.building_name], [labels.suite_name, application.suite_name],
        ...(showProperty ? [[labels.parcel_id, application.parcel_id]] satisfies Answer[] : []),
      ],
    },
    ...(showProperty ? [{
      id: 'owner',
      title: 'Owner and Contractor',
      answers: [[labels.owner_name, application.owner_name] satisfies Answer, ...contractorAnswers(application, labels)],
    }] : []),
    { id: 'project', title: 'Project', answers: projectAnswers(application, { labels, selectedType, selectedUse, showProperty, draft, linkCandidates }) },
    { id: 'documents', title: 'Supporting Documents', answers: files.length ? files : [['Files', ''] satisfies Answer] },
    { id: 'certification', title: 'Certification', answers: [[certification(forSomeoneElse), application.accepted_terms ? 'Yes' : 'No']] },
  ];
}
