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


import { toTimeInputValue } from '../../../core/api.js';
import type { AppForm } from '../../../core/form.js';
import type { AgendaPreferences } from '../types.js';

type Counts = 'posting_notice_hours' | 'hearing_notice_days' | 'code_update_days';

/** Preferences as the server sends them, or as typed: the notice hours and days are then text. */
type PrefsInput = Partial<Omit<AgendaPreferences, Counts>> & Partial<Record<Counts, number | string>>;

/** Preferences as they are sent. */
export function toPayload(prefs: PrefsInput) {
  const bodies = Array.isArray(prefs.bodies) ? prefs.bodies : [];
  return {
    include_item_cover_sheets: !!prefs.include_item_cover_sheets,
    include_page_numbers: !!prefs.include_page_numbers,
    city_name: (prefs.city_name || '').trim(),
    meeting_location: (prefs.meeting_location || '').trim(),
    meeting_time: toTimeInputValue(prefs.meeting_time),
    other_notes: (prefs.other_notes || '').trim(),
    footer_disclosures: (prefs.footer_disclosures || '').trim(),
    bodies,
    proposal_bodies: bodies.filter((b) => prefs.proposal_bodies?.includes(b)),
    sections: Array.isArray(prefs.sections) ? prefs.sections : [],
    categories: (prefs.categories || []).map((c) => ({ name: c.name, warn_on_leave: !!c.warn_on_leave })),
    posting_notice_hours: Number(prefs.posting_notice_hours ?? 72),
    official_newspaper: (prefs.official_newspaper || '').trim(),
    hearing_notice_days: Number(prefs.hearing_notice_days ?? 10),
    code_update_days: Number(prefs.code_update_days ?? 0),
    ordinance_notice_closing: (prefs.ordinance_notice_closing || '').trim(),
  };
}

/** Preferences as the form holds them. */
export function toValues(prefs: AgendaPreferences) {
  const payload = toPayload(prefs);
  return {
    ...payload, posting_notice_hours: String(payload.posting_notice_hours), hearing_notice_days: String(payload.hearing_notice_days),
    code_update_days: String(payload.code_update_days),
  };
}

export type PrefsValues = ReturnType<typeof toValues>;

export type PrefsAppForm = AppForm<PrefsValues>;

/** Names typed to go on a list and not added yet. */
export const NOTHING_TO_ADD = { body: '', section: '', category: '', categoryFinal: false };

/** What the three lists of names are given. */
export interface ListEditorProps {
  form: PrefsAppForm;
  adding: typeof NOTHING_TO_ADD;
  onAdding: (part: Partial<typeof NOTHING_TO_ADD>) => void;
}
