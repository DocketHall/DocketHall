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

import SharedStatusBadge from '../../core/StatusBadge.jsx';

export const COMPLAINT_STATUSES = [
  { value: 'submitted', label: 'Submitted' },
  { value: 'investigating', label: 'Investigating' },
  { value: 'informal_resolution', label: 'Informal Resolution' },
  { value: 'notice_of_violation', label: 'Notice of Violation' },
  { value: 'hearing_requested', label: 'Hearing Requested' },
  { value: 'council_review', label: 'Council / Board Review' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'dismissed', label: 'Dismissed / No Violation' },
];

export const ORDINANCE_PRESETS = [
  'Zoning / Land Use',
  'Property Maintenance / Nuisance',
  'Noise / Animal Control',
  'Sign / Right-of-Way',
  'Other / Unknown',
];

export const ASSISTING_AGENCIES = [
  'City Staff',
  'Law Enforcement',
  'Planning & Zoning',
  'Planning Commission',
  'City Council',
];

export const ENFORCEMENT_STAGES = [
  { value: 'intake', label: 'Intake / Triage' },
  { value: 'courtesy_warning', label: 'Courtesy Warning' },
  { value: 'formal_nov', label: 'Formal Notice of Violation' },
  { value: 'reinspection', label: 'Reinspection Pending / Follow-Up' },
  { value: 'citation', label: 'Administrative Citation / Fine' },
  { value: 'abatement', label: 'Hearing / City Abatement' },
  { value: 'closed', label: 'Closed / In Compliance' },
];

/** Whether nothing more is to be done on a case. */
export const isClosedStatus = (status?: string) => status === 'resolved' || status === 'dismissed';

export function ComplaintStatusBadge({ status }: { status?: string }) {
  return <SharedStatusBadge status={status} label={COMPLAINT_STATUSES.find((s) => s.value === status)?.label} />;
}
