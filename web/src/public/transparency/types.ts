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

import type {
  ComplaintCategoryOut,
  FoiaSummaryOut,
  PerformanceOut,
  PerformanceSummaryOut,
  PermitTurnaroundOut,
} from '../../core/apiTypes/index.js';

/** What `/api/public/performance` answers. */

export type FoiaSummary = FoiaSummaryOut;

export type PerformanceSummary = PerformanceSummaryOut;

export type ComplaintCategory = ComplaintCategoryOut;

export type PermitType = PermitTurnaroundOut;

export interface FoiaDepartment {
  department: string;
  total_requests: number;
  fulfilled_count: number;
  compliance_rate_pct: number | null;
  avg_fulfillment_days: number | null;
}

export type Performance = PerformanceOut;
