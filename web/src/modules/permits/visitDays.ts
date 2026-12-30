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

import { todayIso } from '../../core/api.js';
import type { Inspection } from './detailTypes.js';

/** Whether the day of a visit has passed. */
export const isPastDay = (visit: Pick<Inspection, 'scheduled_date'>) => Boolean(visit.scheduled_date) && visit.scheduled_date < todayIso();

/** A visit whose day has passed and that still has no result. */
export const isPastVisit = (visit: Inspection) => visit.state === 'scheduled' && isPastDay(visit);
