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

import { formatDateOnly } from '../../../core/format.js';
import type { EditedSubmission, TargetAgenda } from '../types.js';

/** A meeting in a list to choose from. The day comes first, because a narrow list cuts off the end. Two boards can hold a "Regular Meeting" on one day. */
export const meetingChoice = ({ title, body, meeting_date }: Pick<TargetAgenda, 'title' | 'body' | 'meeting_date'>) => (
  `${formatDateOnly(meeting_date) || 'No date yet'} · ${title} (${body})`
);

/** The choice for a meeting that is not in the list. Only then are a date and a note asked for. */
export const ANOTHER_DATE = 'other';

export const BLANK_PROPOSAL = {
  title: '',
  section: '',
  targetAgendaId: '',
  targetDate: '',
  targetNote: '',
  motion: '',
  fiscal: '',
  description: '',
};

/** The form's fields, as typed. */
export type ProposalDraft = typeof BLANK_PROPOSAL;

/** A saved submission as the form holds it. */
export function toFields(s: EditedSubmission) {
  return {
    title: s.title || '',
    section: s.section || '',
    targetAgendaId: s.target_agenda_id ? String(s.target_agenda_id) : (s.target_date || s.target_note ? ANOTHER_DATE : ''),
    targetDate: s.target_date || '',
    targetNote: s.target_note || '',
    motion: s.recommended_motion || '',
    fiscal: s.fiscal_impact || '',
    description: s.description || '',
  };
}

/** A submission's fields in the form they are sent. */
export function toPayload(s: {
  title?: string;
  description?: string;
  section?: string;
  recommended_motion?: string;
  fiscal_impact?: string;
  target_agenda_id?: number | string | null;
  target_date?: string | null;
  target_note?: string;
}) {
  return {
    title: (s.title || '').trim(),
    description: (s.description || '').trim(),
    section: (s.section || '').trim(),
    recommended_motion: (s.recommended_motion || '').trim(),
    fiscal_impact: (s.fiscal_impact || '').trim(),
    target_agenda_id: s.target_agenda_id ? Number(s.target_agenda_id) : null,
    target_date: s.target_date || null,
    target_note: (s.target_note || '').trim(),
  };
}

/** What is typed in the form, in the form it is sent. */
export function fieldsToPayload(fields: ProposalDraft) {
  return toPayload({
    title: fields.title,
    description: fields.description,
    section: fields.section,
    recommended_motion: fields.motion,
    fiscal_impact: fields.fiscal,
    target_agenda_id: fields.targetAgendaId === ANOTHER_DATE ? null : fields.targetAgendaId,
    target_date: fields.targetDate,
    target_note: fields.targetNote,
  });
}
