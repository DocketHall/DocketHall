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

import { cityClock, todayIso, weekday } from '../../core/cityTime.js';
import { formatDate } from '../../core/format.js';
import type { Agenda } from './types.js';

/** "Friday, 2 Jan 2099, 6:30 PM", by the city's clock. */
export const postByText = (iso: string) => `${weekday(cityClock(new Date(iso)).day)}, ${formatDate(iso)}`;

export const isLate = (iso: string) => Date.now() > new Date(iso).getTime();

type Meeting = Pick<Agenda, 'meeting_date'>;

/** The day of the meeting has come, so there is something to record. */
export const meetingHasCome = (agenda: Meeting) => Boolean(agenda.meeting_date && agenda.meeting_date <= todayIso());

/** Its day is over, by the city's calendar. A meeting without a date is still to come. */
export const meetingIsOver = (agenda: Meeting) => Boolean(agenda.meeting_date && agenda.meeting_date < todayIso());
