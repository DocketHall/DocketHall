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

import type { UploadKinds } from './uploadKinds.js';

/**
 * A value parsed from JSON that nothing has checked, typed as loosely as Response.json() itself. For answers
 * whose shape varies; where the route's answer is known, name its interface instead.
 */
export type JsonAnswer = Awaited<ReturnType<Response['json']>>;

export interface Verification {
  state: 'none' | 'verified' | 'declined' | 'expired' | 'ended';
  waiting: boolean;
  /** YYYY-MM-DD, or "" */
  until: string;
  reason: string;
  is_resident: boolean;
}

/** An address kept under My Account (api/app/saved_contact.py). Nobody has checked it unless `verification` says so. */
export interface SavedAddress {
  id: number;
  label: string;
  line1: string;
  line2: string;
  city: string;
  state: string;
  zip_code: string;
  connection: 'owner' | 'renter' | 'manager' | 'business' | 'other';
  is_mailing: boolean;
  verification: Verification;
}

/** An account. Which fields come with it depends on the route; `/api/me` answers a MePayload. */
export interface UserPayload {
  id: number;
  username: string;
  role: string;
  permissions?: string[];
  email?: string;
  title?: string;
  is_active?: boolean;
  managed_hosting?: boolean;
  does_staff_work?: boolean;
  has_workspace?: boolean;
  is_platform_support?: boolean;
  first_name?: string;
  last_name?: string;
  phone?: string;
  email_verified?: boolean;
  addresses?: SavedAddress[];
  must_change_password?: boolean;
  /** null only if a platform support token carries no time that can be read */
  session_expires_at?: string | null;
}

/** The signed-in person, from `/api/me` (api/app/sign_in/session_routes.py). */
export interface MePayload extends UserPayload {
  permissions: string[];
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  addresses: SavedAddress[];
  is_default_password: boolean;
  must_change_password: boolean;
  is_platform_support: boolean;
  session_expires_at: string | null;
  managed_hosting: boolean;
  can_manage_infra: boolean;
  does_staff_work: boolean;
  has_workspace: boolean;
  browses_as_resident: boolean;
  min_password_length: number;
}

/** `/api/branding` (BrandingOut in api/app/branding_models.py). */
export interface BrandingAnswer {
  city_title: string;
  city_timezone: string;
  city_timezone_effective: string;
  upload_kinds: UploadKinds;
  has_city_logo: boolean;
  has_hero_image: boolean;
  alert_enabled: boolean;
  alert_level: string;
  alert_title: string;
  alert_message: string;
  alert_link_url: string;
  alert_link_label: string;
  office_address: string;
  office_phone: string;
  records_law_name: string;
  footer_text: string;
  footer_important_numbers: string;
  city_website_url: string;
  city_website_label: string;
  directory_url: string;
  directory_label: string;
  home_heading: string;
  home_intro_body: string;
  home_blog_enabled: boolean;
  home_blog_count: number;
  home_blog_style: 'cards' | 'full';
  home_blog_position: 'above_services' | 'below_services';
  home_blog_heading: string;
  home_hidden_cards: string[];
  demo_mode: boolean;
  managed_hosting: boolean;
  theme_primary: string;
  theme_secondary: string;
  theme_tint: string;
  theme_bg: string;
  theme_surface: string;
  theme_header_bg: string;
  theme_footer_bg: string;
}

/** Branding that may not have arrived, or that was kept from an earlier visit, so any of it may be missing. */
export type BrandingPayload = Partial<BrandingAnswer> & {
  /** /api/branding does not send this. Modules name the type of their public switches by it. */
  public_features?: Record<string, Record<string, boolean>>;
};

export interface NavItem {
  section: string;
  label: string;
  icon?: string;
  badge?: string;
  permission?: string;
  feature?: string;
}

/** A module's entries under one heading of the menu. */
export interface NavGroup {
  id?: string;
  section_title?: string;
  label?: string;
  items?: NavItem[];
}

/**
 * A module in the `modules` list of GET /api/modules (api/app/registry_routes.py), which sends every field but
 * `enabled`. The others are optional because the admin list of modules builds on this type without them.
 */
export interface ModuleStatusPayload {
  id: string;
  name: string;
  /** Only /api/modules/admin sends this; /api/modules lists enabled modules and no others. */
  enabled?: boolean;
  description?: string;
  enabled_features?: Record<string, boolean>;
  nav_groups?: NavGroup[];
}

export type BillType = 'utility' | 'citation' | 'license' | 'misc';

export type BillPaymentStatus = 'unpaid' | 'partial' | 'paid' | 'waived' | 'refunded' | 'rolled_over' | 'certified_to_tax';

/**
 * What every view of a bill has (api/app/payments). The optional fields are those that not every view sends.
 * Amounts are text such as "$1,234.50", or "".
 */
export interface BillPayload {
  id: number;
  reference_number: string;
  bill_type: BillType;
  account_number: string;
  service_address: string;
  /** Every view sends it. Optional because modules/citations/types.ts declares it so. */
  description?: string;
  amount_due: string;
  amount_paid: string;
  /** What is still owed. "$0.00" on a bill that was paid, waived or replaced. */
  balance_due: string;
  /** YYYY-MM-DD, or "" */
  due_date: string;
  payment_status: BillPaymentStatus;
  created_at: string;
  payer_name?: string;
  payer_email?: string;
  dispute_status?: string;
}

/** A bill as staff see it (BillOut in api/app/payments/models.py, filled by row_to_bill in bill_fields.py). */
export interface StaffBill extends BillPayload {
  /** Only in the answer to a change: whether the payer was emailed about it, in the server's words. */
  told?: string;
  description: string;
  paid_at: string | null;
  line_items: { label?: string | null; amount?: string | number | null }[];
  late_fee_applied: boolean;
  dispute_status: '' | 'contested' | 'upheld' | 'dismissed' | 'waived';
  gl_account_code: string;
  statement_meta: Record<string, unknown>;
  payer_name: string;
  payer_email: string;
  payment_method: string;
  payment_ref: string;
  mail_provider: string;
  mail_job_id: string;
  mail_status: string;
  mailed_at: string | null;
  /** The payer's email about this bill waits for staff to send it. */
  notice_held: boolean;
  notes: string;
  created_by: string;
  updated_at: string;
  dispute_notes: string;
  dispute_contact_email: string;
  dispute_contact_phone: string;
}

/** What every route that answers a case sends. */
export interface ComplaintPayload {
  id: number;
  complaint_number: string;
  status: 'submitted' | 'investigating' | 'informal_resolution' | 'notice_of_violation' | 'hearing_requested'
    | 'council_review' | 'resolved' | 'dismissed';
  enforcement_stage: 'intake' | 'courtesy_warning' | 'formal_nov' | 'reinspection' | 'citation' | 'abatement' | 'closed';
  subject_property_address: string;
  ordinance_section: string;
}

/** The columns that every route answering with one of these sends, listed server-side as _PERMIT_COLS. */
export interface PermitPayload {
  id: number;
  permit_number: string;
  /** draft, submitted, under_review and the other states the table allows */
  status: string;
  /** unpaid, paid, waived or refunded */
  payment_status: string;
  property_address: string;
  /** Text such as "$65.00", or "" */
  fee_amount: string;
}
