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

export type Connection = 'owner' | 'renter' | 'manager' | 'business' | 'other';

export type ProofKind = 'utility_bill' | 'lease' | 'tax_statement' | 'photo_id' | 'other';

/** A verification request or verified address as staff see it (api/app/residency_routes.py, `_for_staff`). */
export interface ResidencyRecord {
  id: number;
  name: string;
  email: string;
  phone: string;
  address: string;
  connection: Connection;
  lives_there: boolean;
  proof_kind: ProofKind;
  has_file: boolean;
  file_name: string;
  /** The city's day, YYYY-MM-DD, as are the two dates below. */
  requested_on: string;
  /** This and the two dates are "" until staff have decided. */
  decided_by: string;
  decided_on: string;
  expires_on: string;
}

export interface ResidencyRequest extends ResidencyRecord {
  hints: string[];
}

/** Who counts as a resident, and for how long. The years are text while being typed. */
export interface ResidencyRules {
  enabled: boolean;
  connections: string[];
  must_live_there: boolean;
  owner_years: number | string;
  renter_years: number | string;
}
