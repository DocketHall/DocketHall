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

import type { UserPayload } from '../../../core/types.js';
import type { Complaint, WorkOrder } from '../types.js';

export const EMPTY_INTAKE = {
  intake_channel: 'oral',
  is_anonymous: false,
  complainant_name: '',
  complainant_phone: '',
  subject_property_address: '',
  subject_person_name: '',
  ordinance_section: '',
  date_observed: '',
  conduct_description: '',
};

export type IntakeForm = typeof EMPTY_INTAKE;
export type NovDraft = ReturnType<typeof emptyNov>;
export type ReinspectionDraft = ReturnType<typeof emptyReinspection>;
export type CaseEditForm = ReturnType<typeof caseToForm>;
export type WorkOrderForm = ReturnType<typeof workOrderToForm>;

export const emptyNov = (me?: UserPayload | null) => ({
  // A person's name is printed on the notice, never a sign-in name. The server adds the title on their account.
  issuing_official: [me?.first_name, me?.last_name].filter(Boolean).join(' '),
  violation_date: '',
  violation_time: '',
  observed_violation: '',
  required_action: '',
  compliance_deadline: '',
});

export const emptyReinspection = (me?: UserPayload | null) => ({
  inspect_date: '',
  inspector: me?.username || '',
  outcome: 'scheduled',
  notes: '',
  resolve_if_compliant: false,
});

export const caseToForm = (c: Complaint) => {
  // The selects of the form hand back any text.
  const status: string = c.status || 'submitted';
  const enforcementStage: string = c.enforcement_stage || 'intake';
  return {
    status,
    assigned_to: c.assigned_to || '',
    assisting_agency: c.assisting_agency || 'City Staff',
    ordinance_section: c.ordinance_section || '',
    subject_property_address: c.subject_property_address || '',
    subject_person_name: c.subject_person_name || '',
    investigation_report: c.investigation_report || '',
    internal_notes: c.internal_notes || '',
    council_meeting_date: c.council_meeting_date || '',
    final_resolution: c.final_resolution || '',
    code_section_id: c.code_section_id || 0,
    enforcement_stage: enforcementStage,
    reinspection_date: c.reinspection_date || '',
    citation_amount: c.citation_amount || '',
    nov_observed_violation: c.nov_observed_violation || '',
  };
};

export const workOrderToForm = (wo: Partial<WorkOrder>) => {
  const priority: string = wo.priority || 'normal';
  return {
    assigned_crew: wo.assigned_crew || '',
    priority,
    asset_id: wo.asset_id || '',
    estimated_cost: wo.estimated_cost || '',
    completion_notes: wo.completion_notes || '',
  };
};

/** What the edit dialog opens with. */
export const orderToEdit = (wo: WorkOrder) => ({ id: wo.id, work_order_number: wo.work_order_number, ...workOrderToForm(wo) });
