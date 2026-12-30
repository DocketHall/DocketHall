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

export interface AbuttingOwner {
  name: string;
  address: string;
  parcel_id: string;
}

export interface PlanningData {
  complete_date?: string;
  extension_notice_date?: string;
  zoning_district?: string;
  neighbor_notice_sent_date?: string;
  planning_commission_date?: string;
  public_hearing_date?: string;
  council_hearing_date?: string;
  hearing_time?: string;
  hearing_place?: string;
  hearing_comments_to?: string;
  conditions_of_approval?: string;
  extended_60_days?: boolean;
  /** Its own numbers of days to decide. Nothing means those of its type, and 0 no deadline. */
  decision_days?: number | string | null;
  decision_days_extended?: number | string | null;
  abutting_owners?: AbuttingOwner[];
  agenda_backlog_id?: number;
}

export interface StatutoryClockData {
  started: boolean;
  /** Whether the permit has a deadline to decide, from its type or its own number of days. */
  applies: boolean;
  /** The permit type's own numbers, for a permit that has none of its own. */
  type_days: number | null;
  type_days_extended: number | null;
  days_allowed: number | null;
  days_if_extended: number | null;
  /** The rest is sent once the days count. Until there is a complete date, they count from the day it was submitted. */
  counted_from?: 'complete' | 'submitted';
  start_date?: string;
  extended?: boolean;
  statutory_days: number | null;
  deadline_date: string;
  days_remaining: number | null;
  urgency: 'not_started' | 'completed' | 'overdue' | 'warning' | 'ok';
}
