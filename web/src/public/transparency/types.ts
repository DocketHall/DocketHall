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

/** What `/api/public/performance` answers. */

export interface FoiaSummary {
  total_requests: number;
  fulfilled_count: number;
  on_time_count: number;
  compliance_rate_pct: number | null;
  avg_fulfillment_days: number | null;
}

export interface PerformanceSummary {
  complaints_avg_resolution_days: number | null;
  permits_avg_turnaround_days: number | null;
  foia: FoiaSummary;
}

export interface ComplaintCategory {
  category: string;
  total_cases: number;
  resolved_cases: number;
  avg_resolution_days: number | null;
}

export interface PermitType {
  permit_type: string;
  total_applications: number;
  issued_count: number;
  avg_turnaround_days: number | null;
}

export interface FoiaDepartment {
  department: string;
  total_requests: number;
  fulfilled_count: number;
  compliance_rate_pct: number | null;
  avg_fulfillment_days: number | null;
}

export interface Performance {
  generated_at?: string;
  summary?: PerformanceSummary;
  complaints_by_category?: ComplaintCategory[];
  permits_by_type?: PermitType[];
  foia_by_department?: FoiaDepartment[];
}
