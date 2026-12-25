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

import type { CityForm, FormDraft, FormField } from '../../types.js';

export const FORM_TABS = ['list', 'create', 'notifications'];

export const FIELD_TYPES = [
  ['text', 'Short Text'],
  ['textarea', 'Long Text'],
  ['radio', 'Single Choice / Poll Options (Radio)'],
  ['select', 'Dropdown List (Select)'],
  ['yes_no_explain', 'Yes / No + Explain'],
  ['number', 'Number'],
  ['date', 'Date'],
];

/** Questions about the person filling in the form, which start with the details they have already given. */
export const CONTACT_TYPES = [
  ['name', "Sender's Name"],
  ['email', "Sender's Email"],
  ['phone', "Sender's Phone"],
  ['address', "Sender's Address"],
];

export const typeLabel = (type?: string) => [...FIELD_TYPES, ...CONTACT_TYPES].find(([value]) => value === type)?.[1] || type;

/** The date questions that the date question at `index` (null for a new one) can be held to. */
export const otherDates = (fields: FormField[] | undefined, index: number | null) => (fields || []).filter((f, i) => f.type === 'date' && i !== index);

export const EMPTY_FORM: FormDraft = {
  title: '',
  form_kind: 'form',
  description: '',
  allow_anonymous: true,
  show_poll_results: true,
  closes_at: '',
  is_public: true,
  sort_order: 0,
  forward_emails: '',
  fields: [],
};

export const FORM_NOTIFICATION_EVENTS = [
  {
    key: 'forms_submitted',
    label: 'New Custom Form or Poll Submission',
    description: 'Sent to configured staff recipients whenever a resident submits a standalone form or poll.',
  },
];

export function formToDraft(frm: Partial<CityForm>): FormDraft {
  return {
    title: frm.title || '',
    form_kind: frm.form_kind || 'form',
    description: frm.description || '',
    allow_anonymous: Boolean(frm.allow_anonymous),
    show_poll_results: Boolean(frm.show_poll_results),
    closes_at: frm.closes_at || '',
    is_public: Boolean(frm.is_public),
    sort_order: frm.sort_order || 0,
    forward_emails: frm.forward_emails || '',
    fields: Array.isArray(frm.fields) ? frm.fields : [],
  };
}

export function draftPayload(draft: FormDraft) {
  return {
    ...draft,
    title: draft.title.trim(),
    description: draft.description.trim(),
    closes_at: draft.closes_at || null,
    sort_order: Number(draft.sort_order) || 0,
    forward_emails: (draft.forward_emails || '').trim(),
  };
}
