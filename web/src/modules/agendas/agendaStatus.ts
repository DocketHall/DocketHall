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

import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { toTimeInputValue, todayIso } from '../../core/api.js';
import type { Agenda, AgendaCategory, AgendaSummary } from './types.js';

function isFinalCategory(name: string, categories: AgendaCategory[]) {
  return String(name || '').toLowerCase().startsWith('finalized')
    || categories.some((c) => c.name === name && c.warn_on_leave);
}

function postingNoticeWarning(agenda: Agenda | AgendaSummary, noticeHours: number, defaultMeetingTime: string) {
  if (!(noticeHours > 0) || !agenda.meeting_date) return '';
  const time = toTimeInputValue(agenda.meeting_time || defaultMeetingTime) || '00:00';
  const hoursLeft = (new Date(`${agenda.meeting_date}T${time}:00`).getTime() - Date.now()) / 3600000;
  if (Number.isNaN(hoursLeft) || hoursLeft >= noticeHours) return '';
  const when = hoursLeft < 0 ? 'already in the past' : `only ${Math.floor(hoursLeft)} hour(s) away`;
  return ` Open-Meeting Posting Warning: This meeting is ${when}, which is less than the configured ${noticeHours}-hour posting notice window.`;
}

/** Whether subscribers who were told that the agenda was published will be emailed that it is withdrawn. */
function withdrawalIsEmailed(agenda: Agenda | AgendaSummary, nextStatus: string, categories: AgendaCategory[]) {
  return !!agenda.finalized_at && !isFinalCategory(nextStatus, categories) && !(agenda.meeting_date && agenda.meeting_date < todayIso());
}

interface CategoryChange {
  agenda: Agenda | AgendaSummary;
  nextStatus: string;
  categories: AgendaCategory[];
  noticeHours: number;
  defaultMeetingTime: string;
}

/** Ask before an agenda is published or withdrawn. Resolves true if the change may go ahead. */
export async function confirmCategoryChange({ agenda, nextStatus, categories, noticeHours, defaultMeetingTime }: CategoryChange) {
  if (categories.some((c) => c.name === agenda.status && c.warn_on_leave)) {
    const dest = nextStatus ? ` and moving it to "${nextStatus}"` : '';
    const emailed = withdrawalIsEmailed(agenda, nextStatus, categories) ? ' Subscribers are emailed that the agenda has been withdrawn.' : '';
    if (!(await confirmAction(`Warning: "${agenda.title}" is in "${agenda.status}". Removing it from "${agenda.status}"${dest} may affect published/distributed materials.${emailed} Continue?`))) {
      return false;
    }
  }
  if (isFinalCategory(nextStatus, categories) && !isFinalCategory(agenda.status, categories)) {
    return confirmAction({
      title: 'Finalize agenda',
      message: `Finalize "${agenda.title}"? This publishes the packet and notifies subscribers.${postingNoticeWarning(agenda, noticeHours, defaultMeetingTime)}`,
      confirmLabel: 'Finalize',
      danger: false,
    });
  }
  return true;
}
