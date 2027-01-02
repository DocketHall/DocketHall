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
import type { AppForm } from '../../../core/form.js';
import type { CustomData, LinkedPermit, PermitDetail } from '../detailTypes.js';

export interface QueuedDoc { file: File; category: string; item?: string }
export interface DraftDoc { category: string; name: string; item?: string }
/** A permit this application can depend on. */
export type LinkCandidate = Pick<PermitDetail, 'id' | 'permit_number' | 'permit_type_name' | 'permit_use_name' | 'property_address' | 'status' | 'project_name'>;

/** What the form holds: the fields by the API's names, and what only this page uses. */
export const BLANK = {
  permit_type_id: '',
  permit_use_id: '',
  applicant_name: '',
  applicant_email: '',
  applicant_phone: '',
  property_address: '',
  building_name: '',
  suite_name: '',
  parcel_id: '',
  owner_name: '',
  performed_by: 'contractor',
  manual_contractor: false, // typed by hand, though the city has a list
  contractor_id: '',
  contractor_name: '',
  contractor_license: '',
  project_description: '',
  estimated_value: '',
  project_name: '',
  prerequisite_permit_id: '',
  custom_data: {} as CustomData,
  accepted_terms: false,
  files: [] as QueuedDoc[], // chosen, and not uploaded yet
};

export type Application = typeof BLANK;
export type ApplicationForm = AppForm<Application>;

/** The answers as they are now, for what is drawn from them. */
export const useAnswers = (form: ApplicationForm) => useWatch({ control: form.control }) as Application; // whole: the form starts with every field

/** The saved record behind the form: a draft, or an application that the city sent back. */
export interface Draft {
  /** As this page last read or saved it. */
  permit: PermitDetail;
  /** The city asked for changes to it. */
  correcting: boolean;
  documents: DraftDoc[];
}

export const prerequisiteOf = (permit: PermitDetail | undefined): LinkedPermit | null => (
  (permit?.linked_permits || []).find((l) => l.direction === 'prerequisite') || null
);

const text = (value: string | null | undefined) => value || '';
const idText = (value: number | null | undefined) => (value ? String(value) : '');

export const draftOf = (permit: PermitDetail): Draft => ({
  permit,
  correcting: permit.status === 'needs_info',
  documents: (permit.documents || []).filter((doc) => !doc.is_superseded).map((doc) => ({
    category: text(doc.doc_category), name: text(doc.filename), ...(doc.checklist_item ? { item: doc.checklist_item } : {}),
  })),
});

export function answersOf(d: PermitDetail): Application {
  const byContractor = Boolean(d.contractor_id || d.contractor_name || d.contractor_license);
  return {
    permit_type_id: idText(d.permit_type_id),
    permit_use_id: idText(d.permit_use_id),
    applicant_name: text(d.applicant_name),
    applicant_email: text(d.applicant_email),
    applicant_phone: text(d.applicant_phone),
    property_address: text(d.property_address),
    building_name: text(d.building_name),
    suite_name: text(d.suite_name),
    parcel_id: text(d.parcel_id),
    owner_name: text(d.owner_name),
    // An application from before this was saved says it by naming a contractor or none.
    performed_by: d.performed_by || (byContractor ? 'contractor' : 'owner'),
    manual_contractor: byContractor && !d.contractor_id,
    contractor_id: idText(d.contractor_id),
    contractor_name: text(d.contractor_name),
    contractor_license: text(d.contractor_license),
    project_description: text(d.project_description),
    estimated_value: text(d.estimated_value),
    project_name: text(d.project_name),
    prerequisite_permit_id: idText(prerequisiteOf(d)?.permit_id),
    custom_data: d.custom_data || {},
    accepted_terms: Boolean(d.accepted_terms),
    files: [],
  };
}
