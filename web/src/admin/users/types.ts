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

import type { UserPayload } from '../../core/types.js';

/** An account as `/api/users` sends it (api/app/users.py). */
export interface DirectoryUser extends UserPayload {
  first_name: string;
  last_name: string;
  title: string;
  email: string;
  is_active: boolean;
  email_verified: boolean;
  created_at: string;
  last_login_at: string | null;
  permissions: string[];
  effective_permissions: string[];
  totp_enabled: boolean;
}

/** `POST /api/users`: the only answer that holds the password. */
export interface CreatedUser extends Omit<DirectoryUser, 'totp_enabled'> {
  generated_password: string;
  /** Whether an email that lets them choose a password is on its way. */
  invited: boolean;
}

/** `POST /api/users/{id}/reset-password`. */
export interface PasswordReset {
  id: number;
  username: string;
  generated_password: string;
}

/** `POST /api/users/{id}/send-verification-email`. */
export interface VerificationSent {
  ok: true;
  already_verified: boolean;
  message: string;
}

/** `/api/users/positions`. */
export interface PositionsAnswer {
  positions: Position[];
  type_permissions: TypePermissions;
}

/** `POST /api/auth/totp/setup`. */
export interface TotpSetup {
  secret: string;
  otpauth_uri: string;
  /** "" when the code cannot be drawn. */
  qr_svg: string;
}

/** One entry of the permissions catalog (`all_permissions_catalog`). */
export interface CatalogPermission {
  key: string;
  label: string;
  module: string;
  module_name: string;
}

export interface PermissionGroup {
  id: string;
  title: string;
  items: CatalogPermission[];
}

export interface Position {
  key: string;
  label: string;
  role: string;
  permissions: string[];
}

export type TypePermissions = Record<string, string[]>;

export interface TemporaryPassword {
  username: string;
  password: string;
  /** For a new account: where the invitation went, or "" when none was sent. */
  invitedAt?: string;
}
