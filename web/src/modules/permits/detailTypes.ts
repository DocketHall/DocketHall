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

/**
 * Shapes of the permit data that the screens in this module's subfolders read, as the routes in
 * api/app/modules/permits send it. A caught error is read `as Error`: `api()` only throws those.
 */

import type { Dispatch, SetStateAction } from 'react';
import type { UserPayload } from '../../core/types.js';
import type {
  AssignableStaffOut,
  ChecklistDocumentOut,
  ContractorCheckOut,
  ContractorDocumentOut,
  ContractorOut,
  CustomFieldOut,
  DocumentChecklistOut,
  FeeEntryOut,
  FeeSummaryOut,
  LatestSurveyOut,
  LinkedPermitOut,
  MapParcelOut,
  ParcelOut,
  PermitActivityLogOut,
  PermitChecklistDetailOut,
  PermitDetailOut,
  PermitDocumentOut,
  PermitInspectionOut,
  PermitMessageOut,
  PermitSurveyOut,
  PermitWorkflowStepOut,
  PermitWorkflowTemplateOut,
  PortalSettingsOut,
  PropertyProfileOut,
  RegisteredContractorOut,
  StaffPermitTypeOut,
  StaffPermitUseOut,
  ValuationBracketOut,
} from '../../core/apiTypes/index.js';

export type { AbuttingOwner, PlanningData, StatutoryClockData } from './planningTypes.js';

export type { ShowToast } from '../../core/toast.jsx';

/** The signed-in user, with what My Account adds. */
export type Me = UserPayload & {
  first_name?: string;
  last_name?: string;
  addresses?: import('../../core/savedAddresses.js').SavedAddress[];
};

export type ValuationBracket = ValuationBracketOut;

export type PortalSettings = PortalSettingsOut;

export type CustomField = CustomFieldOut;

export type TemplateStep = PermitWorkflowTemplateOut;

export type PermitType = StaffPermitTypeOut;

export type ChecklistDocument = ChecklistDocumentOut;

/** One line of a permit's document checklist. */
export type ChecklistItem = DocumentChecklistOut;

export type PermitUse = StaffPermitUseOut;

export interface Catalog {
  /** Complete from the server; empty in what a screen holds until it arrives. */
  settings: Partial<PortalSettings>;
  types: PermitType[];
  uses: PermitUse[];
}

export type PermitDocument = PermitDocumentOut;

export type WorkflowStep = PermitWorkflowStepOut;

export type ChecklistEntry = PermitChecklistDetailOut;

export type Inspection = PermitInspectionOut;

/** What PATCH /inspections/{id} accepts from these screens. The server turns an unknown status into pending. */
export interface InspectionChanges {
  result?: string;
  accept_request?: boolean;
  scheduled_date?: string;
  requested_window?: string;
  inspector?: string;
  notes?: string;
  checklist?: (Omit<ChecklistEntry, 'status'> & { status: string })[];
}

/** An inspection as GET /inspections/queue lists it. */
export type QueueInspection = PermitInspectionOut;

export type PermitMessage = PermitMessageOut;

export type ActivityEntry = PermitActivityLogOut;

export type FeeEntry = FeeEntryOut;

export type FeeSummary = FeeSummaryOut;

/** Another permit this one depends on, enables or goes with. */
export type LinkedPermit = LinkedPermitOut;

export type CustomData = PermitDetail['custom_data'];

export type PermitStatus = PermitDetail['status'];

/** A permit with everything recorded on it. */
export type PermitDetail = PermitDetailOut;

export type StaffUser = AssignableStaffOut;

export type ContractorDocument = ContractorDocumentOut;

/** A whole registration, as staff and its own holder get it. */
export type Contractor = ContractorOut;

/** One line of GET /contractors/registered, the list an applicant picks from. */
export type RegisteredContractor = RegisteredContractorOut;

/** What a license lookup says about a contractor. */
export type ContractorCheck = ContractorCheckOut;

export type Parcel = ParcelOut;

/** What both parcel lists send, enough to find and open one. */
export type ListedParcel = Pick<Parcel, 'id' | 'parcel_id' | 'address' | 'owner_name'>;

/** A parcel as GET /parcels/map lists it, with what is open on it. */
export type MapParcel = MapParcelOut;

/** A survey as GET /surveys/lookup names the latest one. */
export type SurveyLookup = LatestSurveyOut;

/** A survey on a property's profile. */
export type Survey = PermitSurveyOut;

/** Everything recorded at one property. `parcel.id` is null when the property is not registered. */
export type PropertyProfile = PropertyProfileOut;

/** What `useRecordForm` hands back, for one set of values. */
export interface RecordForm<T> {
  form: T;
  setForm: Dispatch<SetStateAction<T>>;
  changes: () => Partial<T>;
  opened: () => object;
  markSaved: () => void;
  reset: () => void;
}
