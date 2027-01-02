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

import type {
  AddressVerificationOut,
  BillOut,
  BrandingOut,
  MeOut,
  NavGroupOut,
  NavItemOut,
  SavedAddressOut,
} from './apiTypes/index.js';

export type Verification = AddressVerificationOut;

/** An address kept under My Account (api/app/saved_contact.py). Nobody has checked it unless `verification` says so. */
export type SavedAddress = SavedAddressOut;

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
  /** Staff, and council members whom the city gave it. */
  uses_staff_assistant?: boolean;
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
export type MePayload = MeOut;

/** `/api/branding` (BrandingOut in api/app/branding_models.py). */
export type BrandingAnswer = BrandingOut;

/** Branding that may not have arrived, or that was kept from an earlier visit, so any of it may be missing. */
export type BrandingPayload = Partial<BrandingAnswer> & {
  /** /api/branding does not send this. Modules name the type of their public switches by it. */
  public_features?: Record<string, Record<string, boolean>>;
};

export type NavItem = NavItemOut;

/** A module's entries under one heading of the menu. */
export type NavGroup = NavGroupOut;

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

/** A record in a form: these numbers are text while they are typed. */
export type WhileTyped<T, K extends keyof T> = Omit<T, K> & Record<K, number | string>;

export type BillType = BillOut['bill_type'];

export type BillPaymentStatus = BillOut['payment_status'];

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
export type StaffBill = BillOut;

