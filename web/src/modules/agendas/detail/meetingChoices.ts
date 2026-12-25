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

import { categoryBadgeClass, toTimeInputValue } from '../../../core/api.js';
import type { Agenda, AgendaCategory } from '../types.js';

/** What the header and meeting details offer, worked out from the loaded agenda and preferences. */
export function meetingChoices(agenda: Agenda, configuredBodies: string[], configuredCategories: AgendaCategory[]) {
  const unreadableTime = agenda.meeting_time && !toTimeInputValue(agenda.meeting_time) ? agenda.meeting_time : '';
  const bodyOpts = [...configuredBodies];
  if (agenda.body && !bodyOpts.includes(agenda.body)) bodyOpts.unshift(agenda.body);

  const catNames = configuredCategories.map(c => c.name);
  if (agenda.status && !catNames.includes(agenda.status)) catNames.unshift(agenda.status);

  const showFinalized = Boolean(agenda.finalized_at && categoryBadgeClass(agenda.status, configuredCategories) === 'badge active');
  const logs = Array.isArray(agenda.activity_log) ? agenda.activity_log : [];
  return { unreadableTime, bodyOpts, catNames, showFinalized, logs };
}
