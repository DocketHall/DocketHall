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

/**
 * A value parsed from JSON that nothing has checked, typed as loosely as Response.json() itself. For answers
 * whose shape varies; where the route's answer is known, name its interface instead.
 */
export type JsonAnswer = Awaited<ReturnType<Response['json']>>;

export interface Verification {
  state: 'none' | 'verified' | 'declined' | 'expired' | 'ended';
  waiting: boolean;
  until: string;
  reason: string;
  is_resident: boolean;
}

/** An address kept under My Account (api/app/my_account.py). Nobody has checked it unless `verification` says so. */
export interface SavedAddress {
  id: number;
  label: string;
  line1: string;
  line2: string;
  city: string;
  state: string;
  zip_code: string;
  connection: string;
  is_mailing: boolean;
  verification?: Verification;
}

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
  first_name?: string;
  last_name?: string;
  phone?: string;
  email_verified?: boolean;
  addresses?: SavedAddress[];
  must_change_password?: boolean;
  session_expires_at?: string;
}

export interface BrandingPayload {
  city_title?: string;
  theme_primary?: string;
  theme_accent?: string;
  theme_secondary?: string;
  theme_tint?: string;
  theme_bg?: string;
  theme_surface?: string;
  theme_header_bg?: string;
  theme_footer_bg?: string;
  has_city_logo?: boolean;
  demo_mode?: boolean;
  alert_enabled?: boolean;
  alert_message?: string;
  enabled_modules?: string[];
  public_features?: Record<string, Record<string, boolean>>;
}

export interface NavItem {
  section: string;
  label: string;
  icon?: string;
}

/** A module's entries under one heading of the menu. */
export interface NavGroup {
  section_title?: string;
  label?: string;
  items?: NavItem[];
}

export interface ModuleStatusPayload {
  id: string;
  name: string;
  enabled: boolean;
  description?: string;
  enabled_features?: Record<string, boolean>;
  nav_groups?: NavGroup[];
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
  account_number?: string;
  payer_email?: string;
  service_address?: string;
  description?: string;
  gl_account_code?: string;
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
