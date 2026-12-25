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
 * Shapes of the data the API sends that more than one feature reads. A feature's own shapes go in its
 * folder's types.ts. See docs/TYPESCRIPT.md.
 */

export interface UserPayload {
  id: number;
  username: string;
  role: string;
  permissions?: string[];
  email?: string;
  is_active?: boolean;
  managed_hosting?: boolean;
  does_staff_work?: boolean;
  is_platform_support?: boolean;
}

export interface BrandingPayload {
  city_title?: string;
  theme_primary?: string;
  theme_accent?: string;
  alert_enabled?: boolean;
  alert_message?: string;
  enabled_modules?: string[];
  public_features?: Record<string, Record<string, boolean>>;
}

export interface ModuleStatusPayload {
  id: string;
  name: string;
  enabled: boolean;
  description?: string;
}

export interface BillPayload {
  id: number;
  reference_number: string;
  bill_type: 'utility' | 'citation' | 'license' | 'misc';
  payer_name: string;
  amount_due: string;
  amount_paid?: string;
  payment_status: string;
  due_date?: string;
}

export interface ComplaintPayload {
  id: number;
  complaint_number: string;
  status: string;
  enforcement_stage?: string;
  subject_property_address?: string;
  ordinance_section?: string;
}

export interface PermitPayload {
  id: number;
  permit_number: string;
  status: string;
  payment_status: string;
  property_address?: string;
  fee_amount?: string;
}
