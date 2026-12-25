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

/** A verification request or verified address as staff see it (api/app/residency_routes.py, `_for_staff`). */
export interface ResidencyRecord {
  id: number;
  name: string;
  email: string;
  phone: string | null;
  address: string;
  connection: string;
  lives_there: boolean;
  proof_kind: string;
  has_file: boolean;
  file_name: string | null;
  requested_at: string;
  decided_by: string | null;
  decided_at: string;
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

/** What core/usePagedList.js returns, for the rows of one list. */
export interface PagedList<Row> {
  items: Row[];
  setItems: (update: (rows: Row[]) => Row[]) => void;
  error: string;
  loading: boolean;
  loaded: boolean;
  hasMore: boolean;
  reload: () => unknown;
  loadMore: () => unknown;
}
