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

import { counted } from '../../core/words.js';
import type { Tone } from '../../core/Tag.jsx';
import { UNDECIDED_STATUSES } from './statuses.js';
import type { PermitDetail, StatutoryClockData } from './detailTypes.js';

/** Marked only once it is close. */
export const DEADLINE_TONES: Record<string, Tone> = { overdue: 'danger', warning: 'warn' };

type Waiting = { status: string; statutory_clock?: Partial<StatutoryClockData> | null };

/** The deadline of an application that still waits for a decision, or null when it has none. The server works it out. */
export function openDeadline(permit: Waiting) {
  const clock = permit.statutory_clock;
  if (!clock?.started || !clock.deadline_date || !UNDECIDED_STATUSES.includes(permit.status)) return null;
  return { ...clock, date: clock.deadline_date, days: Number(clock.days_remaining) };
}

/** "3 days left", "Due today" or "Overdue by 1 day". */
export function timeLeft(days: number) {
  if (days < 0) return `Overdue by ${counted(-days, 'day')}`;
  return days === 0 ? 'Due today' : `${counted(days, 'day')} left`;
}

/** Whether there is anything about planning and zoning to show an applicant. */
export function hasPlanning(permit: Pick<PermitDetail, 'planning_data' | 'statutory_clock'>) {
  const { extended_60_days: _, decision_days: days, decision_days_extended: extended, ...facts } = permit.planning_data || {};
  return Boolean(permit.statutory_clock?.applies || days || extended)
    || Object.values(facts).some((value) => (Array.isArray(value) ? value.length > 0 : Boolean(value)));
}
