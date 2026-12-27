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

/** Programs of repeated inspections, such as rental and fire, as the API sends them. */

export interface ComplianceProgram {
  /** Whether its certificate can be opened, or first needs an administrator's reason. */
  certificate_state: 'passed' | 'override' | 'needs_reason';
  id: number;
  program_type: string;
  property_address: string;
  parcel_id: string;
  unit_count: number;
  owner_name: string;
  local_agent_name: string;
  local_agent_phone: string;
  local_agent_email: string;
  cycle_months: number;
  /** Dates are YYYY-MM-DD, or blank. */
  last_inspected_date: string;
  next_inspection_date: string;
  last_result: 'pending' | 'passed' | 'failed' | 'conditional';
  inspector: string;
  certificate_number: string;
  status: ComplianceStatus;
  notes: string;
  /** The status itself when the program is not active. */
  due_status: Exclude<ComplianceStatus, 'active'> | 'unscheduled' | 'overdue' | 'due_soon' | 'ok';
  days_until_due: number | null;
  certificate_override_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ComplianceStatus = 'active' | 'non_compliant' | 'suspended' | 'inactive';
