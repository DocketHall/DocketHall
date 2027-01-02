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

export const EMPTY_EVENT = {
  title: '',
  event_date: '',
  start_time: '',
  end_time: '',
  location: '',
  category: 'Community Event',
  description: '',
  is_public: true,
};

/** A new event can repeat. Each day then is an event of its own, so an event that is there has nothing to choose. */
export const NEW_EVENT = { ...EMPTY_EVENT, repeats: '', repeats_until: '' };

/** Today and later first (soonest at the top), then past dates with the latest first. */
export function upcomingFirst<R extends { event_date: string }>(rows: R[]) {
  const today = todayIso();
  const upcoming = rows.filter((r) => r.event_date >= today);
  const past = rows.filter((r) => !(r.event_date >= today));
  return [...upcoming, ...past.reverse()];
}
